import { describe, expect, it } from "vitest";
import { fieldErrors } from "@magpie/api-utils";
import { BowerConfigSchema, type BowerConnectResponse, type OpenBowerSignalColumn, type StepInputsResponse } from "@magpie/schema";

import { savedEntryError } from "@/app/_lib/form-check";

import {
  BOWER_FIELD,
  BOWER_FORM,
  NEW_SIGNAL_START,
  SIGNAL_MADE_ID,
  TEST_ONCE_MADE,
  addedRows,
  columnFill,
  columnSourcePath,
  goneColumns,
  presetSource,
  rowsForSignal,
  startedFrom,
  stepFieldErrors,
  unfilledColumns,
  withNewSignal,
  withNotConnected,
  withSavedSignal,
  withSignal,
  type BowerValues,
} from ".";

const SIGNAL = "01JSIGNAL00000000000000000";
const EXTRACT = "01JEXTRACT0000000000000000";

const COLUMNS: OpenBowerSignalColumn[] = [
  { key: "c_title", label: "Job title", type: "text" },
  { key: "c_link", label: "Link", type: "url" },
  { key: "c_company", label: "Company", type: "text" },
];

const INPUTS: StepInputsResponse = {
  item: [
    { field: "title", label: "title", column_type: null },
    { field: "url", label: "url", column_type: null },
    { field: "job_title", label: "job_title", column_type: null },
  ],
  steps: [{ step: EXTRACT, rank: 0, kind: "extract", fields: ["company", "salary"], runs_after: false }],
};

/** A step's values with a signal and rows. */
function filled(rows: BowerValues["rows"]): BowerValues {
  return { ...BOWER_FORM.empty(), signalId: SIGNAL, rows };
}

describe("a new OpenBower step", () => {
  it("starts with no signal and no columns, in batches every 15 minutes like every delivery step", () => {
    const empty = BOWER_FORM.empty();
    expect(empty).toMatchObject({ signalId: null, rows: [], delivery: "digest", every: { amount: "15", unit: "minutes" } });
    // A signal and at least one column are needed before it saves.
    expect(BOWER_FORM.check(empty)).toEqual({
      required: [BOWER_FIELD.SIGNAL_ID, BOWER_FIELD.COLUMNS],
      problems: {},
      // A list that needs a part says which, not "Required".
      said: { [BOWER_FIELD.COLUMNS]: "Add at least one column." },
    });
  });

  it("needs each row's From picked, said on its row", () => {
    const values = filled([columnFill("c_title", "title"), columnFill("c_link")]);
    expect(BOWER_FORM.check(values).required).toEqual([columnSourcePath(1)]);
  });

  it("sends the signal, its rows by column key, and no URL", () => {
    const values = filled([columnFill("c_title", "title"), columnFill("c_company", { step: EXTRACT, field: "company" })]);
    const config = BOWER_FORM.toConfig(values);
    expect(config).toEqual({
      signal_id: SIGNAL,
      url: null,
      columns: { c_title: "title", c_company: { step: EXTRACT, field: "company" } },
      delivery: "digest",
      digest_interval_seconds: 900,
    });
    expect(BowerConfigSchema.safeParse(config).success).toBe(true);
  });
});

describe("a saved OpenBower step", () => {
  const saved = {
    signal_id: SIGNAL,
    url: null,
    columns: { c_title: "title", c_company: { step: EXTRACT, field: "company" } },
    delivery: "digest",
    digest_interval_seconds: 3600,
    later_setting: "kept",
  };

  it("opens on its signal, rows and cadence, and saves them back with what it doesn't show", () => {
    const values = BOWER_FORM.fromConfig(saved);
    expect(values.signalId).toBe(SIGNAL);
    expect(values.rows.map((row) => [row.column, row.source])).toEqual([
      ["c_title", "title"],
      ["c_company", { step: EXTRACT, field: "company" }],
    ]);
    expect(values).toMatchObject({ delivery: "digest", every: { amount: "1", unit: "hours" } });
    expect(BOWER_FORM.toConfig(values, saved)).toEqual(saved);
  });

  it("always sends signal_id, so a save is never read as a client too old to know it", () => {
    const config = BOWER_FORM.toConfig(BOWER_FORM.fromConfig(saved), saved);
    expect(config).toHaveProperty("signal_id", SIGNAL);
  });

  it("opens one with its own URL on no signal, its rows kept: picking one moves it", () => {
    const own = { url: "https://bower.example.com/***", columns: { c_title: "title" }, delivery: "instant" };
    const values = BOWER_FORM.fromConfig(own);
    expect(values.signalId).toBeNull();
    expect(values.rows.map((row) => row.column)).toEqual(["c_title"]);
    expect(BOWER_FORM.check(values).required).toEqual([BOWER_FIELD.SIGNAL_ID]);
    const moved = BOWER_FORM.toConfig({ ...values, signalId: SIGNAL }, own);
    expect(moved).toMatchObject({ signal_id: SIGNAL, url: null });
  });

  it("can't show a cadence or an entry it doesn't know", () => {
    expect(BOWER_FORM.unreadable!({ ...saved, delivery: "hourly" })).toEqual(["Delivery"]);
    expect(BOWER_FORM.unreadable!({ ...saved, columns: { c_title: 7 } })).toEqual(["Columns"]);
    expect(BOWER_FORM.unreadable!(saved)).toEqual([]);
  });
});

describe("the server's refusal of a row", () => {
  it("lands on the row of the column it names", () => {
    const body = { config: { "columns.c_company": ["Step 1 (extract) has no field 'company'"] } };
    const { fields, other } = stepFieldErrors(fieldErrors(body), BOWER_FORM.fields, BOWER_FORM.maps);
    expect(other).toBeNull();
    expect(savedEntryError(fields, BOWER_FIELD.COLUMNS, "c_company")).toBe("Step 1 (extract) has no field 'company'");
    expect(savedEntryError(fields, BOWER_FIELD.COLUMNS, "c_title")).toBeUndefined();
  });

  it("lands a refused signal under Send to", () => {
    const body = { config: { signal_id: ["there's no saved OpenBower signal x"] } };
    const { fields } = stepFieldErrors(fieldErrors(body), BOWER_FORM.fields, BOWER_FORM.maps);
    expect(fields[BOWER_FIELD.SIGNAL_ID]).toBe("there's no saved OpenBower signal x");
  });
});

describe("a signal's columns in the step", () => {
  it("offers only the columns no row fills, in the signal's order", () => {
    const rows = [columnFill("c_link", "url")];
    expect(unfilledColumns(COLUMNS, rows).map((column) => column.key)).toEqual(["c_title", "c_company"]);
  });

  // This step goes after the Extract step (rank 0).
  const AFTER_EXTRACT = 1;

  it("presets a Text column's From from a field, then an earlier step's output, matching its label or key by name", () => {
    expect(presetSource(COLUMNS[0]!, INPUTS, AFTER_EXTRACT)).toBe("job_title"); // "Job title" ~ job_title
    expect(presetSource(COLUMNS[2]!, INPUTS, AFTER_EXTRACT)).toEqual({ step: EXTRACT, field: "company" });
    expect(presetSource({ key: "c_x", label: "Note", type: "text" }, INPUTS, AFTER_EXTRACT)).toBeNull(); // no match
    expect(presetSource(COLUMNS[0]!, null, AFTER_EXTRACT)).toBeNull(); // the fields not read yet
  });

  it("leaves a column of any other type for the person to pick, even when a name matches", () => {
    // `url` matches by name, but a URL column could refuse it (the whole push), so it's not guessed.
    expect(presetSource({ key: "c_url", label: "url", type: "url" }, INPUTS, AFTER_EXTRACT)).toBeNull();
    expect(presetSource({ key: "c_title", label: "title", type: "datetime" }, INPUTS, AFTER_EXTRACT)).toBeNull();
  });

  it("never presets from a step after this one, which hasn't run for the item yet", () => {
    // This step goes first, so the Extract step comes after it: only an API
    // from before the order rule still lists it.
    expect(presetSource(COLUMNS[2]!, INPUTS, 0)).toBeNull();
  });

  it("adds every column picked, each preset where it can be", () => {
    const rows = addedRows(COLUMNS, INPUTS, AFTER_EXTRACT);
    expect(rows.map((row) => [row.column, row.source])).toEqual([
      ["c_title", "job_title"],
      ["c_link", null],
      ["c_company", { step: EXTRACT, field: "company" }],
    ]);
  });

  it("notes a row whose column the signal no longer has, and still saves it", () => {
    const rows = [columnFill("c_title", "title"), columnFill("c_posted", "published_at")];
    expect([...goneColumns(COLUMNS, rows)]).toEqual(["c_posted"]);
    const values = filled(rows);
    expect(BOWER_FORM.check(values)).toEqual({ required: [], problems: {} });
    expect(BOWER_FORM.toConfig(values).columns).toEqual({ c_title: "title", c_posted: "published_at" });
  });

  it("keeps, on another signal, only the rows for columns it shares by key", () => {
    const rows = [columnFill("c_title", "title"), columnFill("c_other", "url")];
    expect(rowsForSignal(rows, COLUMNS).map((row) => row.column)).toEqual(["c_title"]);
  });

  it("moves a step onto a signal, picked or just imported, keeping only the rows it can take", () => {
    // A step on another signal, then one imported in Settings: the read that
    // brings it back holds its columns, and the rows follow them.
    const before = filled([columnFill("c_title", "title"), columnFill("c_old", "url")]);
    const imported = { id: "01JIMPORTED000000000000000", columns: COLUMNS };
    const after = withSignal(before, imported);
    expect(after.signalId).toBe(imported.id);
    expect(after.rows.map((row) => row.column)).toEqual(["c_title"]);
  });
});

describe("an OpenBower step with New signal picked", () => {
  const STARTING: BowerConnectResponse = {
    dry_run: true,
    external_id: null,
    signal_id: null,
    action: null,
    signal_name: "Hiring watch",
    columns: [
      { key: "", label: "Company", type: "text", field: "company", source: { step: EXTRACT, field: "company" } },
      { key: "", label: "Title", type: "text", field: "title", source: "title" },
    ],
    unmatched_fields: [],
    left_out_fields: [],
  };

  function picked(): BowerValues {
    return { ...withNewSignal(BOWER_FORM.empty()), newSignal: startedFrom(STARTING) };
  }

  it("turns Send test off until it's made, described by the line under Send to", () => {
    expect(BOWER_FORM.testOff?.(picked())).toEqual({ reason: TEST_ONCE_MADE, describedBy: SIGNAL_MADE_ID });
    // A saved signal: its test on.
    const saved = withSignal(picked(), { id: SIGNAL, columns: [] });
    expect(saved.newSignal).toBeNull();
    expect(BOWER_FORM.testOff?.(saved)).toBeNull();
  });

  it("points the step at the signal the server saved when the step wasn't, so a save again makes nothing", () => {
    const after = withSavedSignal(picked(), {
      error: "step_not_saved",
      detail: "…",
      signal_id: SIGNAL,
      signal_name: "Hiring watch",
      column_map: { f_company: { step: EXTRACT, field: "company" }, f_title: "title" },
    });
    expect(after.newSignal).toBeNull();
    expect(after.signalId).toBe(SIGNAL);
    expect(after.rows.map(({ column, source }) => ({ column, source }))).toEqual([
      { column: "f_company", source: { step: EXTRACT, field: "company" } },
      { column: "f_title", source: "title" },
    ]);
  });

  it("not connected on a save: the line stands for the signal, its name and columns kept", () => {
    const values = { ...picked(), newSignal: { ...startedFrom(STARTING), name: "Leads" } };
    const missing = withNotConnected(values, { code: "connection_missing", message: "x" }).newSignal;
    expect(missing).toMatchObject({ start: NEW_SIGNAL_START.NOT_CONNECTED, problem: "connection_missing", name: "Leads" });
    expect(missing?.columns).toHaveLength(2);
    // Any other failure isn't one, and saying so of it is a bug; so is no new signal.
    expect(() => withNotConnected(values, { message: "x" })).toThrow();
    expect(() => withNotConnected(BOWER_FORM.empty(), { code: "connection_missing", message: "x" })).toThrow();
  });
});
