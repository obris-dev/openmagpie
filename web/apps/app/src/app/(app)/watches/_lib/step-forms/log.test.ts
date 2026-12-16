import { readFileSync } from "node:fs";

import { describe, expect, it } from "vitest";
import { fieldErrors } from "@magpie/api-utils";
import { LogConfigSchema } from "@magpie/schema";

import { INTERVAL_UNIT, type IntervalUnit } from "@/app/_lib/interval";

import {
  FIELD_NAME_MAX,
  LOG_FIELD,
  LOG_FORM,
  LOG_MAX_FIELDS,
  inputGroups,
  inputRow,
  logRowPath,
  savedRowError,
  sourceLabel,
  stepFieldErrors,
  type LogValues,
} from ".";

const CONTRACT = new URL("../../../../../../../../../packages/openmagpie-schema/schema.json", import.meta.url);
const EXTRACT = "01JEXTRACT0000000000000000";
const INPUTS = {
  item: [{ field: "title", label: "Title" }],
  steps: [{ step: EXTRACT, rank: 0, kind: "extract", fields: ["company", "role"] }],
};

describe("a new log step", () => {
  it("starts with the post's title and url, a digest every 15 minutes", () => {
    const config = LOG_FORM.toConfig(LOG_FORM.empty());
    expect(config).toEqual({
      fields: { title: "title", url: "url" },
      delivery: "digest",
      digest_interval_seconds: 900,
      prefix: "[watch]",
    });
    expect(LOG_FORM.check(LOG_FORM.empty())).toEqual({ required: [], problems: {} });
  });
});

describe("a saved log step", () => {
  it("reads back as it was and keeps what the form doesn't show", () => {
    const config = {
      fields: { Who: { step: EXTRACT, field: "company" }, link: "url" },
      delivery: "digest",
      digest_interval_seconds: 7_200,
      prefix: "[hiring]",
      later_setting: true,
    };
    const values = LOG_FORM.fromConfig(config);
    expect(values.every).toEqual({ amount: "2", unit: INTERVAL_UNIT.HOURS });
    // A key the CLI saved as `Who` keeps it while its name is left alone.
    expect(LOG_FORM.toConfig(values, config)).toEqual(config);
  });

  it("always sends its map, empty when every row is gone", () => {
    const values: LogValues = { ...LOG_FORM.fromConfig({ fields: { title: "title" } }), rows: [] };
    expect(LOG_FORM.toConfig(values).fields).toEqual({});
  });

  it("sends no interval as each post comes", () => {
    const values = { ...LOG_FORM.empty(), delivery: "instant" as const };
    expect(LOG_FORM.toConfig(values).digest_interval_seconds).toBe(0);
  });
});

describe("checking a log step", () => {
  const withRows = (...names: string[]): LogValues => ({
    ...LOG_FORM.empty(),
    rows: names.map((name) => inputRow("title", name)),
  });

  it("asks for each row's name, one that makes a key, and no two the same", () => {
    expect(LOG_FORM.check(withRows("", "!!!", "Who", "who"))).toEqual({
      required: [logRowPath(0)],
      problems: { [logRowPath(1)]: "Use letters a to z or numbers.", [logRowPath(3)]: "Another field is saved as who." },
    });
  });

  it("asks for a digest of 1 minute to 7 days, and nothing as each post comes", () => {
    const BOUNDS = "Choose between 1 minute and 7 days.";
    const every = (amount: string, unit: IntervalUnit = INTERVAL_UNIT.MINUTES) => ({ ...LOG_FORM.empty(), every: { amount, unit } });
    expect(LOG_FORM.check(every("0.5")).problems[LOG_FIELD.EVERY]).toBe(BOUNDS);
    expect(LOG_FORM.check(every("")).problems[LOG_FIELD.EVERY]).toBe(BOUNDS);
    expect(LOG_FORM.check(every("8", INTERVAL_UNIT.DAYS)).problems[LOG_FIELD.EVERY]).toBe(BOUNDS);
    expect(LOG_FORM.check(every("1")).problems).toEqual({});
    expect(LOG_FORM.check(every("7", INTERVAL_UNIT.DAYS)).problems).toEqual({});
    expect(LOG_FORM.check({ ...every(""), delivery: "instant" }).problems).toEqual({});
  });

  it("names a prefix off its default under Advanced", () => {
    expect(LOG_FORM.changed(LOG_FORM.empty())).toEqual([]);
    expect(LOG_FORM.changed({ ...LOG_FORM.empty(), prefix: "[hiring]" })).toEqual(["Prefix [hiring]"]);
    expect(LOG_FORM.changed({ ...LOG_FORM.empty(), prefix: "" })).toEqual(["No prefix"]);
  });

  it("holds its bounds to the contract", () => {
    // The map's own bounds aren't in the generated types (the generator
    // leaves a record's size and key limits out), so they're read from the
    // contract itself; a value's are in the types.
    const contract = JSON.parse(readFileSync(CONTRACT, "utf8")) as {
      $defs: { LogConfig: { properties: { fields: { maxProperties: number; propertyNames: { maxLength: number } } } } };
    };
    const fields = contract.$defs.LogConfig.properties.fields;
    expect(fields.maxProperties).toBe(LOG_MAX_FIELDS);
    expect(fields.propertyNames.maxLength).toBe(FIELD_NAME_MAX);
    const fits = (source: string) => LogConfigSchema.safeParse({ delivery: "instant", fields: { who: source } }).success;
    expect(fits("t".repeat(FIELD_NAME_MAX))).toBe(true);
    expect(fits("t".repeat(FIELD_NAME_MAX + 1))).toBe(false);
  });
});

describe("the server's refusal of a row", () => {
  it("lands on the row saved as its key", () => {
    const body = { config: { "fields.who.[key]": ["too long"], "fields.pay.step_output.field": ["no such field"] } };
    const { fields, other } = stepFieldErrors(fieldErrors(body), LOG_FORM.fields, LOG_FORM.maps);
    expect(other).toBeNull();
    expect(savedRowError(fields, "who")).toBe("too long");
    expect(savedRowError(fields, "pay")).toBe("no such field");
    expect(savedRowError(fields, "wh")).toBeUndefined();
  });

  it("still folds a refusal of the whole map to the list", () => {
    const { fields } = stepFieldErrors({ "config.fields": "too many" }, LOG_FORM.fields, LOG_FORM.maps);
    expect(fields).toEqual({ fields: "too many" });
  });
});

describe("what a log step can add", () => {
  it("lists the post's fields, then each step's outputs, leaving out what rows take", () => {
    const rows = [inputRow("title"), inputRow({ step: EXTRACT, field: "company" })];
    expect(inputGroups({ ...INPUTS, item: [...INPUTS.item, { field: "url", label: "Url" }] }, rows, null)).toEqual([
      { heading: "The post", items: ["url"] },
      { heading: "Step 1: Extract", items: [{ step: EXTRACT, field: "role" }] },
    ]);
    // A group with nothing left to add isn't listed.
    expect(inputGroups(INPUTS, [...rows, inputRow({ step: EXTRACT, field: "role" })], null)).toEqual([]);
  });

  it("numbers the other steps as they'll be once a new step goes in", () => {
    const heading = (insertAt: number | null) => inputGroups(INPUTS, [], insertAt)[1]?.heading;
    expect(heading(null)).toBe("Step 1: Extract");
    expect(heading(1)).toBe("Step 1: Extract"); // added after it
    expect(heading(0)).toBe("Step 2: Extract"); // added before it, which moves it down
  });

  it("names where a row's value comes from", () => {
    const company = { step: EXTRACT, field: "company" };
    expect(sourceLabel("title", null, null)).toEqual({ field: "title", step: null });
    expect(sourceLabel(company, INPUTS, null)).toEqual({ field: "company", step: "Step 1: Extract" });
    expect(sourceLabel({ step: "gone", field: "x" }, INPUTS, null)).toEqual({ field: "x", step: "Another step" });
    // Until the steps are read, no step rather than one that reads as gone.
    expect(sourceLabel(company, null, null)).toEqual({ field: "company", step: null });
  });
});

