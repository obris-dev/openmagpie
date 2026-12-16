import { describe, expect, it } from "vitest";
import { fieldErrors } from "@magpie/api-utils";

import { savedEntryError } from "@/app/_lib/form-check";
import { INTERVAL_UNIT, type IntervalUnit } from "@/app/_lib/interval";

import {
  LOG_FIELD,
  LOG_FORM,
  inputRow,
  mapRowPath,
  stepFieldErrors,
  type LogValues,
} from ".";

const EXTRACT = "01JEXTRACT0000000000000000";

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
      required: [mapRowPath(LOG_FIELD.FIELDS, 0)],
      problems: { [mapRowPath(LOG_FIELD.FIELDS, 1)]: "Use letters a to z or numbers.", [mapRowPath(LOG_FIELD.FIELDS, 3)]: "Another field is saved as who." },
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
});

describe("the server's refusal of a row", () => {
  it("lands on the row saved as its key", () => {
    const body = { config: { "fields.who.[key]": ["too long"], "fields.pay.step_output.field": ["no such field"] } };
    const { fields, other } = stepFieldErrors(fieldErrors(body), LOG_FORM.fields, LOG_FORM.maps);
    expect(other).toBeNull();
    expect(savedEntryError(fields, LOG_FIELD.FIELDS, "who")).toBe("too long");
    expect(savedEntryError(fields, LOG_FIELD.FIELDS, "pay")).toBe("no such field");
    expect(savedEntryError(fields, LOG_FIELD.FIELDS, "wh")).toBeUndefined();
  });

  it("still folds a refusal of the whole map to the list", () => {
    const { fields } = stepFieldErrors({ "config.fields": "too many" }, LOG_FORM.fields, LOG_FORM.maps);
    expect(fields).toEqual({ fields: "too many" });
  });
});

describe("a saved log step the form can't show", () => {
  it("names a cadence or an entry newer than the app", () => {
    expect(LOG_FORM.unreadable?.({ fields: { title: "title" }, delivery: "instant", prefix: "[w]" })).toEqual([]);
    expect(LOG_FORM.unreadable?.({ fields: { who: 3 }, delivery: "weekly" })).toEqual(["Delivery", "What it logs"]);
  });
});
