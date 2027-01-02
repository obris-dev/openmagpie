import { readFileSync } from "node:fs";

import { describe, expect, it } from "vitest";
import { BowerConfigSchema, LogConfigSchema, WebhookConfigSchema } from "@magpie/schema";

import { newCheck } from "@/app/_lib/form-check";

import {
  BOWER_FORM,
  FIELD_NAME_MAX,
  columnFill,
  LOG_FORM,
  DELIVERY_MAP,
  DELIVERY_MAX_FIELDS,
  checkDelivery,
  deliveryConfig,
  deliveryOf,
  mapRows,
  WEBHOOK_FORM,
  inputGroups,
  inputRow,
  mapRowPath,
  sourceLabel,
} from ".";

/** The contract, read off disk: the generated types leave a record's size
 * and key limits out. */
const REPO = "../../../../../../../../../";
const CONTRACT = new URL(`${REPO}packages/openmagpie-schema/schema.json`, import.meta.url);

const EXTRACT = "01JEXTRACT0000000000000000";
const INPUTS = {
  item: [{ field: "title", label: "Title", column_type: null }],
  steps: [{ step: EXTRACT, rank: 0, kind: "extract", fields: ["company", "role"], runs_after: false }],
};

describe("what a delivery step can add", () => {
  it("lists the post's fields, then each step's outputs, leaving out what rows take", () => {
    const rows = [inputRow("title"), inputRow({ step: EXTRACT, field: "company" })];
    expect(inputGroups({ ...INPUTS, item: [...INPUTS.item, { field: "url", label: "Url", column_type: null }] }, rows, null)).toEqual([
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
    // Added before it, which moves it down: an API from before the order rule
    // still lists a step below the new one's place.
    expect(heading(0)).toBe("Step 2: Extract");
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


describe("a delivery step's map, by its name", () => {
  it("reads, sends and checks the map the kind names (OpenBower's `columns`, not only `fields`)", () => {
    const spec = mapRows(DELIVERY_MAP.COLUMNS, "Columns");
    const values = deliveryOf({ [DELIVERY_MAP.COLUMNS]: { c_title: "title" }, delivery: "instant" }, spec);
    expect(values.rows.map((row) => row.name)).toEqual(["c_title"]);
    expect(deliveryConfig(values, spec)).toEqual({
      [DELIVERY_MAP.COLUMNS]: { c_title: "title" },
      delivery: "instant",
      digest_interval_seconds: 0,
    });
    const check = newCheck();
    checkDelivery({ ...values, rows: [inputRow("title", "")] }, spec, check);
    expect(check.required).toEqual([mapRowPath(DELIVERY_MAP.COLUMNS, 0)]);
  });
});

describe("a delivery step's bounds", () => {
  type MapBounds = { maxProperties: number; propertyNames: { maxLength: number } };
  const contract = JSON.parse(readFileSync(CONTRACT, "utf8")) as {
    $defs: Record<string, { properties: Record<string, MapBounds> }>;
  };

  it.each([
    ["LogConfig", "fields"],
    ["WebhookConfig", "fields"],
    ["BowerConfig", "columns"],
  ])("holds %s's map to the contract", (name, map) => {
    const fields = contract.$defs[name]!.properties[map]!;
    expect(fields.maxProperties).toBe(DELIVERY_MAX_FIELDS);
    expect(fields.propertyNames.maxLength).toBe(FIELD_NAME_MAX);
  });

  it.each([
    ["LogConfig", (source: string) => LogConfigSchema.safeParse({ delivery: "instant", fields: { who: source } }).success],
    [
      "WebhookConfig",
      (source: string) =>
        WebhookConfigSchema.safeParse({ url: "https://h.example.com/in", method: "POST", delivery: "instant", fields: { who: source } })
          .success,
    ],
  ])("holds %s's entry values to the field name limit", (_, fits) => {
    expect(fits("t".repeat(FIELD_NAME_MAX))).toBe(true);
    expect(fits("t".repeat(FIELD_NAME_MAX + 1))).toBe(false);
  });

  it("sends what the contract takes, for a new step of each kind", () => {
    expect(LogConfigSchema.safeParse(LOG_FORM.toConfig(LOG_FORM.empty())).success).toBe(true);
    const webhook = { ...WEBHOOK_FORM.empty(), url: "https://hooks.example.com/in", secret: "t" };
    expect(WebhookConfigSchema.safeParse(WEBHOOK_FORM.toConfig(webhook)).success).toBe(true);
    const bower = { ...BOWER_FORM.empty(), signalId: "01JSIGNAL00000000000000000", rows: [columnFill("c_title", "title")] };
    expect(BowerConfigSchema.safeParse(BOWER_FORM.toConfig(bower)).success).toBe(true);
  });
});
