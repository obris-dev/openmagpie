import { describe, expect, it } from "vitest";
import { FAILURE, NOT_FOUND_CODE, RESULT, type ApiResult } from "@magpie/api-utils";
import type { BowerConnectResponse, StepInputsResponse } from "@magpie/schema";

import { newCheck } from "@/app/_lib/form-check";

import {
  CONNECT_OUTCOME,
  NEW_COLUMN_NAME_MAX,
  NEW_SIGNAL_NAME_MAX,
  NEW_SIGNAL_START,
  NOT_READ,
  STEP_SAVE,
  STEP_SIGNAL_FIELD,
  connectOutcome,
  connectPlace,
  madeWhen,
  newColumnPath,
  newSignalRefusal,
  notReadWords,
  notSavedWords,
  readyAgain,
  startedFrom,
  startingWrite,
  withColumns,
  withConnectionProblem,
  type NewColumn,
  type NewSignal,
} from ".";
import { checkNewSignal, newSignalWrite } from "./new-signal";

const EXTRACT = "01JEXTRACT0000000000000000";
const SIGNAL = "01JSIGNAL00000000000000000";

/** A dry run of the connect with no columns named: the server's starting set. */
const STARTING: BowerConnectResponse = {
  dry_run: true,
  external_id: null,
  signal_id: null,
  action: null,
  signal_name: "Hiring watch",
  columns: [
    { key: "", label: "Company name", type: "text", field: "company_name", source: { step: EXTRACT, field: "company_name" } },
    { key: "", label: "Title", type: "text", field: "title", source: "title" },
    { key: "", label: "Url", type: "url", field: "url", source: "url" },
  ],
  unmatched_fields: [],
  left_out_fields: ["author", "occurred_at"],
};

const INPUTS: StepInputsResponse = {
  item: [
    { field: "title", label: "Title", column_type: "text" },
    { field: "url", label: "Url", column_type: "url" },
    { field: "occurred_at", label: "Occurred at", column_type: "datetime" },
  ],
  steps: [
    {
      step: EXTRACT,
      rank: 0,
      kind: "extract",
      fields: ["company_name", "salary"],
      outputs: [
        { field: "company_name", label: "Company name", column_type: "text" },
        { field: "salary", label: "Salary", column_type: "text" },
      ],
      runs_after: false,
    },
  ],
};

function ready(): NewSignal {
  return startedFrom(STARTING);
}

function withNotConnectedSignal(signal: NewSignal): NewSignal {
  const unconnected = withConnectionProblem(signal, { code: "connection_missing", message: "x" });
  if (!unconnected) throw new Error("not a connection problem");
  return unconnected;
}

describe("a new signal's starting columns", () => {
  it("are the server's: its name, and each column's name, type and source, in its order", () => {
    const signal = ready();
    expect(signal.start).toBe(NEW_SIGNAL_START.READY);
    expect(signal.name).toBe("Hiring watch");
    expect(signal.columns.map(({ label, type, source }) => ({ label, type, source }))).toEqual([
      { label: "Company name", type: "text", source: { step: EXTRACT, field: "company_name" } },
      { label: "Title", type: "text", source: "title" },
      { label: "Url", type: "url", source: "url" },
    ]);
  });

  it("are read with no name or columns, so the server starts them, and no step timing to refuse", () => {
    expect(startingWrite()).toEqual({ new_signal: true, delivery: "instant" });
  });

  it("are read, and saved, at the step's place: a saved step by id, a new one by rank, none when it goes last", () => {
    expect(connectPlace({ stepId: "s1", rank: 2 })).toEqual({ step_id: "s1" });
    expect(connectPlace({ insertAt: 1 })).toEqual({ rank: 1 });
    expect(connectPlace({ insertAt: 3, atEnd: true })).toEqual({});
  });

  it("read again after OpenBower wasn't connected, keep what was typed, else start as the server does", () => {
    const typed = withNotConnectedSignal({ ...ready(), name: "Leads" });
    expect(readyAgain(typed, STARTING)).toMatchObject({ start: NEW_SIGNAL_START.READY, name: "Leads", problem: undefined });
    const never = { ...ready(), columns: [], name: "", start: NEW_SIGNAL_START.NOT_CONNECTED };
    expect(readyAgain(never, STARTING)).toMatchObject({ start: NEW_SIGNAL_START.READY, name: "Hiring watch" });
  });
});

describe("Add a column", () => {
  it("names and types an added field as the fields list says, after the rest", () => {
    const signal = withColumns(ready(), ["occurred_at", { step: EXTRACT, field: "salary" }], INPUTS);
    expect(signal.columns.slice(3).map(({ label, type }) => ({ label, type }))).toEqual([
      { label: "Occurred at", type: "datetime" },
      { label: "Salary", type: "text" },
    ]);
  });

  it("leaves out a field the signal already has", () => {
    expect(withColumns(ready(), ["title"], INPUTS).columns).toHaveLength(3);
  });
});

describe("checking a new signal", () => {
  it("bounds its name and each column's by the contract's own limits", () => {
    expect(NEW_SIGNAL_NAME_MAX).toBeGreaterThan(0);
    expect(NEW_COLUMN_NAME_MAX).toBeGreaterThan(0);
  });

  function checked(signal: NewSignal) {
    const check = newCheck();
    checkNewSignal(signal, check);
    return check;
  }

  it("needs its columns read first: the line standing for them takes the focus", () => {
    for (const start of [NEW_SIGNAL_START.LOADING, NEW_SIGNAL_START.NOT_CONNECTED, NEW_SIGNAL_START.FAILED]) {
      expect(checked({ ...ready(), start }).required).toEqual([STEP_SIGNAL_FIELD.LINE]);
    }
  });

  it("needs a name, a column, each named, no two alike", () => {
    expect(checked({ ...ready(), name: "  " }).required).toEqual([STEP_SIGNAL_FIELD.NAME]);
    const none = checked({ ...ready(), columns: [] });
    expect(none.required).toEqual([STEP_SIGNAL_FIELD.COLUMNS]);
    expect(none.said).toEqual({ [STEP_SIGNAL_FIELD.COLUMNS]: "Add at least one column." });
    const [company, title, url] = ready().columns as [NewColumn, NewColumn, NewColumn];
    expect(checked({ ...ready(), columns: [company, { ...title, label: " " }, url] }).required).toEqual([newColumnPath(1)]);
    // Said on the later row, as typed (ignoring case and spaces at the ends).
    expect(checked({ ...ready(), columns: [company, { ...title, label: " company NAME " }] }).problems).toEqual({
      [newColumnPath(1)]: "Another column is named Company name.",
    });
  });
});

describe("saving a new signal with the step", () => {
  it("sends its trimmed name and columns with the step's timing", () => {
    const signal = { ...ready(), name: " Leads ", columns: ready().columns.map((c) => ({ ...c, label: ` ${c.label} ` })) };
    expect(newSignalWrite(signal, { delivery: "instant", every: { amount: "15", unit: "minutes" } })).toEqual({
      new_signal: true,
      name: "Leads",
      columns: [
        { label: "Company name", source: { step: EXTRACT, field: "company_name" } },
        { label: "Title", source: "title" },
        { label: "Url", source: "url" },
      ],
      delivery: "instant",
      digest_interval_seconds: 0,
    });
  });

  it("says when it's made by the drawer's own button", () => {
    expect(madeWhen(STEP_SAVE.add)).toBe("Made in OpenBower when you add the step");
    expect(madeWhen(STEP_SAVE.save)).toBe("Made in OpenBower when you save the step");
  });

  it("files a refusal under the field it's about, the rest above the buttons", () => {
    expect(
      newSignalRefusal({
        name: "Another signal is named Leads.",
        "columns[1].source": "The watch's items have no field x.",
        "columns[0].label": "Enter the column's name.",
        digest_interval_seconds: "too short",
        step_id: "this watch has no OpenBower step s9",
      }),
    ).toEqual({
      fields: {
        [STEP_SIGNAL_FIELD.NAME]: "Another signal is named Leads.",
        [newColumnPath(1)]: "The watch's items have no field x.",
        [newColumnPath(0)]: "Enter the column's name.",
        digest_interval_seconds: "too short",
      },
      other: "this watch has no OpenBower step s9",
    });
  });

  it("says the signal saved and the step not in the drawer's own words, by its own button", () => {
    const refusal = { error: "step_not_saved" as const, detail: "…", signal_id: SIGNAL, signal_name: "Hiring watch", column_map: {} };
    expect(notSavedWords(refusal, STEP_SAVE.add)).toBe(
      "Hiring watch was made in OpenBower and saved, but the step wasn't. Add step to save it.",
    );
  });

  it("says which connection problem, keeping the name and columns typed", () => {
    const missing = withConnectionProblem({ ...ready(), name: "Leads" }, { code: "connection_missing", message: "x" });
    expect(missing).toMatchObject({ start: NEW_SIGNAL_START.NOT_CONNECTED, problem: "connection_missing", name: "Leads" });
    // Missing: the line's own words; a key OpenBower stopped taking: the server's.
    expect(missing?.said).toBeUndefined();
    expect(missing?.columns).toHaveLength(3);
    const refused = withConnectionProblem(ready(), { code: "connection_reconnect", message: "OpenBower refused the saved key." });
    expect(refused).toMatchObject({ problem: "connection_reconnect", said: "OpenBower refused the saved key." });
    // Any other failure isn't one.
    expect(withConnectionProblem(ready(), { code: "chain_full", message: "x" })).toBeNull();
  });
});

describe("a connect's answer", () => {
  const failed = (failure: Partial<Extract<ApiResult<BowerConnectResponse>, { status: "error" }>>) =>
    connectOutcome({ status: RESULT.ERROR, reason: FAILURE.REFUSED, message: "said", ...failure });

  it("the starting columns from a dry run; saved with its signal's id; saved but unread without one", () => {
    expect(connectOutcome({ status: RESULT.OK, data: STARTING })).toEqual({ kind: CONNECT_OUTCOME.STARTING, answer: STARTING });
    const answer = { ...STARTING, dry_run: false, signal_id: SIGNAL };
    expect(connectOutcome({ status: RESULT.OK, data: answer })).toEqual({ kind: CONNECT_OUTCOME.SAVED, signalId: SIGNAL });
    // A real save naming no signal, or an answer off the contract: saved all the same.
    expect(connectOutcome({ status: RESULT.OK, data: { ...answer, signal_id: null } })).toEqual({ kind: CONNECT_OUTCOME.SAVED_UNREAD });
    expect(failed({ reason: FAILURE.CONTRACT, httpStatus: 201 })).toEqual({ kind: CONNECT_OUTCOME.SAVED_UNREAD });
  });

  it("maybe made when it went out and failed: retrying could make a second signal", () => {
    // OpenBower's 502, this server's own 500, no answer in time.
    for (const failure of [{ httpStatus: 502 }, { httpStatus: 500 }, { reason: FAILURE.UNREACHABLE }]) {
      expect(failed(failure).kind).toBe(CONNECT_OUTCOME.MAYBE_MADE);
    }
  });

  it("the signal saved and the step not, from the 409's own fields", () => {
    const body = { error: "step_not_saved", detail: "…", signal_id: SIGNAL, signal_name: "Leads", column_map: { f_title: "title" } };
    expect(failed({ httpStatus: 409, code: "step_not_saved", body })).toMatchObject({
      kind: CONNECT_OUTCOME.NOT_SAVED,
      refusal: { signal_id: SIGNAL, signal_name: "Leads" },
    });
  });

  it("not connected, by its code", () => {
    const outcome = failed({ httpStatus: 409, code: "connection_reconnect", message: "OpenBower refused the saved key." });
    expect(outcome).toMatchObject({ kind: CONNECT_OUTCOME.NOT_CONNECTED, failure: { code: "connection_reconnect" } });
  });

  it("gone: the watch's coded 404, or the step it's for no longer on the watch", () => {
    expect(failed({ reason: FAILURE.MISSING, httpStatus: 404, code: NOT_FOUND_CODE })).toEqual({ kind: CONNECT_OUTCOME.GONE });
    const noStep = { step_id: ["this watch has no OpenBower step s9: leave `step_id` out to add a new one"] };
    expect(failed({ httpStatus: 400, body: noStep })).toEqual({ kind: CONNECT_OUTCOME.GONE });
    // Any 404 isn't: an older API's missing route is one too.
    expect(failed({ reason: FAILURE.MISSING, httpStatus: 404 }).kind).not.toBe(CONNECT_OUTCOME.GONE);
  });

  it("a starting columns' read that failed says what the server refused, else that they couldn't be loaded", () => {
    expect(notReadWords(failed({ httpStatus: 400, code: "chain_full", message: "Full.", body: { error: "chain_full", detail: "Full." } }))).toBe("Full.");
    for (const failure of [{ httpStatus: 502 }, { reason: FAILURE.UNREACHABLE }, { reason: FAILURE.CONTRACT, httpStatus: 200 }]) {
      expect(notReadWords(failed(failure))).toBe(NOT_READ);
    }
  });

  it("refused: under its fields, the rest above the buttons, the message when nothing else says it", () => {
    expect(failed({ httpStatus: 400, body: { name: ["Another signal is named Leads."] } })).toEqual({
      kind: CONNECT_OUTCOME.REFUSED,
      fields: { [STEP_SIGNAL_FIELD.NAME]: "Another signal is named Leads." },
      other: null,
    });
    expect(failed({ httpStatus: 400, code: "chain_full", body: { error: "chain_full", detail: "Full." } })).toMatchObject({
      kind: CONNECT_OUTCOME.REFUSED,
      other: expect.any(String),
    });
  });
});
