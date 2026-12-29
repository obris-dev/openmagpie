import { describe, expect, it } from "vitest";
import { fieldErrors } from "@magpie/api-utils";
import { ExtractConfigSchema } from "@magpie/schema";

import { withoutEdited } from "@/app/_lib/form-check";

import {
  EXTRACT_FORM,
  EXTRACT_INSTRUCTIONS_MAX,
  EXTRACT_MAX_FIELDS,
  FIELD_DESCRIPTION_MAX,
  FIELD_NAME_MAX,
  ROW_PART,
  editedFields,
  fieldKey,
  fieldRow,
  rowKey,
  rowPath,
  stepFieldErrors,
  type ExtractValues,
} from ".";

const values = (fields: [string, string][], rest: Partial<ExtractValues> = {}): ExtractValues => ({
  ...EXTRACT_FORM.empty(),
  fields: fields.map(([name, description]) => fieldRow({ name, description })),
  ...rest,
});

describe("a field's key", () => {
  it("gives every new key one style, a valid one too", () => {
    expect(fieldKey("move_type")).toBe("move_type");
    expect(fieldKey("Company")).toBe("company");
    expect(fieldKey("  role-title ")).toBe("role-title");
  });

  it("keeps a saved key while its name is left as it was, so an edit never renames it", () => {
    const [row] = EXTRACT_FORM.fromConfig({ fields: [{ name: "Company", description: "d" }] }).fields;
    expect(rowKey(row!)).toBe("Company");
    expect(rowKey({ ...row!, name: "Company " })).toBe("Company");
    expect(rowKey({ ...row!, name: "Company name" })).toBe("company_name");
    expect(rowKey(fieldRow({ name: "Company", description: "d" }))).toBe("company");
  });

  it("makes a typed phrase one, as GitHub names a repository", () => {
    expect(fieldKey("Company name")).toBe("company_name");
    expect(fieldKey("Who's  hiring?")).toBe("whos_hiring");
    expect(fieldKey("Café / bar")).toBe("cafe_bar");
    expect(fieldKey(" -- Start date -- ")).toBe("start_date");
    expect(fieldKey("Start - end")).toBe("start_end");
    expect(fieldKey("a--b")).toBe("a-b");
  });

  it("is empty when nothing usable is left, and cut at the contract's 64", () => {
    expect(fieldKey("!!!")).toBe("");
    expect(fieldKey("")).toBe("");
    expect(fieldKey("a".repeat(80))).toHaveLength(64);
    expect(fieldKey(`${"word ".repeat(20)}`)).toHaveLength(64);
    // Cut where a separator falls, it doesn't end on one.
    expect(fieldKey(`${"a".repeat(63)} b`)).toBe("a".repeat(63));
  });
});

describe("the extract's form", () => {
  it("starts with one empty field to fill in, reading linked articles", () => {
    const empty = EXTRACT_FORM.empty();
    expect(empty.fields).toHaveLength(1);
    expect(empty.readLinked).toBe(true);
    expect(EXTRACT_FORM.check(empty)).toEqual({
      // In the row's order: the drawer focuses the first.
      required: [rowPath(0, ROW_PART.DESCRIPTION), rowPath(0, ROW_PART.NAME)],
      problems: {},
    });
  });

  it("opens a saved step and sends it back as it was, keeping settings it doesn't show", () => {
    const saved = {
      fields: [
        { name: "move_type", description: "One of: hire, promotion" },
        { name: "school", description: "The institution" },
      ],
      instructions: "The subject is the person hired.",
      fetch_external_content: false,
      engine: { kind: "", model: "gpt-x" },
      connection_id: "c1",
      set_by_the_cli: 3,
    };
    const opened = EXTRACT_FORM.fromConfig(saved);
    expect(opened.fields.map((row) => row.name)).toEqual(["move_type", "school"]);
    expect(EXTRACT_FORM.toConfig(opened, saved)).toEqual(saved);
    expect(EXTRACT_FORM.changed(opened)).toEqual(["Skips linked articles"]);
  });

  it("sends each name as its key, and descriptions and instructions trimmed", () => {
    const config = EXTRACT_FORM.toConfig(values([["Company name", "  The company hiring "]], { instructions: " x " }));
    expect(config.fields).toEqual([{ name: "company_name", description: "The company hiring" }]);
    expect(config.instructions).toBe("x");
    // A new step runs on the account's default LLM.
    expect(config.connection_id).toBeNull();
    expect(ExtractConfigSchema.safeParse(config).success).toBe(true);
  });

  it("opens a step with no fields on one empty one", () => {
    expect(EXTRACT_FORM.fromConfig({}).fields).toHaveLength(1);
  });

  it("asks for each row's name and description", () => {
    expect(EXTRACT_FORM.check(values([["company", ""], ["", "x"]])).required).toEqual([
      rowPath(0, ROW_PART.DESCRIPTION),
      rowPath(1, ROW_PART.NAME),
    ]);
  });

  it("refuses a name with nothing usable, and a second field saved as one key", () => {
    const { problems } = EXTRACT_FORM.check(
      values([
        ["Company name", "a"],
        ["!!!", "b"],
        ["company_name", "c"],
      ]),
    );
    expect(problems).toEqual({
      [rowPath(1, ROW_PART.NAME)]: "Use letters a to z or numbers.",
      [rowPath(2, ROW_PART.NAME)]: "Another field is saved as company_name.",
    });
  });

  it("blames the new row for a clash, never the saved one left as it was", () => {
    const opened = EXTRACT_FORM.fromConfig({ fields: [{ name: "company", description: "d" }] });
    const fields = [fieldRow({ name: "Company", description: "d" }), ...opened.fields];
    expect(EXTRACT_FORM.check({ ...opened, fields }).problems).toEqual({
      [rowPath(0, ROW_PART.NAME)]: "Another field is saved as company.",
    });
  });

  it("holds its boxes to the contract's limits", () => {
    const fields = (n: number, name = "f", description = "d") =>
      Array.from({ length: n }, (_, i) => ({ name: `${name}${i}`, description }));
    const fits = (config: object) => ExtractConfigSchema.safeParse(config).success;
    expect(fits({ fields: fields(EXTRACT_MAX_FIELDS) })).toBe(true);
    expect(fits({ fields: fields(EXTRACT_MAX_FIELDS + 1) })).toBe(false);
    // One digit follows the name.
    expect(fits({ fields: fields(1, "n".repeat(FIELD_NAME_MAX - 1)) })).toBe(true);
    expect(fits({ fields: fields(1, "n".repeat(FIELD_NAME_MAX)) })).toBe(false);
    expect(fits({ fields: fields(1, "f", "d".repeat(FIELD_DESCRIPTION_MAX)) })).toBe(true);
    expect(fits({ fields: fields(1, "f", "d".repeat(FIELD_DESCRIPTION_MAX + 1)) })).toBe(false);
    expect(fits({ fields: fields(1), instructions: "i".repeat(EXTRACT_INSTRUCTIONS_MAX) })).toBe(true);
    expect(fits({ fields: fields(1), instructions: "i".repeat(EXTRACT_INSTRUCTIONS_MAX + 1) })).toBe(false);
  });
});

describe("a refused extract", () => {
  const shown = EXTRACT_FORM.fields;

  it("puts a row's message on that row, and the list's under Fields", () => {
    expect(
      stepFieldErrors(
        {
          "config.fields[1].name": "must match the pattern",
          "config.fields": "names must be unique",
          "config.engine.model": "pick its connection",
        },
        shown,
      ),
    ).toEqual({
      fields: { "fields[1].name": "must match the pattern", fields: "names must be unique", engine: "pick its connection" },
      other: null,
    });
  });

  it("lands the server's own refusal body on the row's boxes", () => {
    // What the step endpoints send: `{config: pydantic_errors_to_drf(...)}`.
    const body = { config: { "fields[1].name": ["bad"], "fields[2]": ["whole row"] } };
    const { fields } = stepFieldErrors(fieldErrors(body), shown);
    expect(fields).toEqual({ [rowPath(1, ROW_PART.NAME)]: "bad", [rowPath(2)]: "whole row" });
  });

  it("maps every value to a field the form shows", () => {
    expect(Object.values(EXTRACT_FORM.fieldOf).every((field) => EXTRACT_FORM.fields.includes(field))).toBe(true);
  });

  it("clears a field's messages, its rows' too, once it's edited", () => {
    const before = values([["a", "x"]]);
    const after = { ...before, fields: [...before.fields, fieldRow()] };
    const edited = editedFields(EXTRACT_FORM, before, after);
    expect(edited).toEqual(["fields"]);
    expect(
      withoutEdited({ fields: "unique", "fields[1].name": "bad", "fields.x": "nested", instructions: "long" }, edited),
    ).toEqual({ instructions: "long" });
  });
});
