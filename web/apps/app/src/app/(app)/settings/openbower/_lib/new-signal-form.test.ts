// A new signal's form: what it starts from, what Create signal needs, what
// it sends, how a refusal is split, and a create OpenBower didn't answer.
import { OpenBowerSignalCreateSchema } from "@magpie/schema";
import { fieldErrors } from "@magpie/api-utils";
import { describe, expect, it } from "vitest";

import {
  COLUMNS_MAX,
  COLUMN_TYPE_OPTIONS,
  MAYBE_MADE,
  checkNewSignalForm,
  columnLabelPath,
  connectionRefusalOf,
  createFooterOf,
  newSignalFormOf,
  newSignalWriteOf,
  splitNewSignalRefusal,
} from "./new-signal-form";

describe("new signal form", () => {
  it("starts with no name and one text column", () => {
    const values = newSignalFormOf();
    expect(values.name).toBe("");
    expect(values.columns.map((row) => [row.label, row.type])).toEqual([["", "text"]]);
  });

  it("needs the name, then each column's label, in the drawer's order", () => {
    const values = newSignalFormOf();
    values.columns.push({ key: "b", label: "Link", type: "url" }, { key: "c", label: " ", type: "text" });
    expect(checkNewSignalForm(values).required).toEqual(["name", columnLabelPath(0), columnLabelPath(2)]);
  });

  it("says a column named as an earlier one on the later row, as the server compares them", () => {
    const values = {
      name: "X",
      columns: [
        { key: "a", label: "Company", type: "text" as const },
        { key: "b", label: "Link", type: "url" as const },
        { key: "c", label: " company ", type: "text" as const },
      ],
    };
    // FAILS (sent, then refused above the whole list) without the check.
    expect(checkNewSignalForm(values).problems).toEqual({ [columnLabelPath(2)]: "Another column is named Company." });
    expect(checkNewSignalForm({ ...values, columns: values.columns.slice(0, 2) }).problems).toEqual({});
  });

  it("sends the name and each column's label and type in order, never a row's key", () => {
    const values = {
      name: " Hiring leads ",
      columns: [
        { key: "a", label: " Company ", type: "text" as const },
        { key: "b", label: "Link", type: "url" as const },
      ],
    };
    expect(newSignalWriteOf(values)).toEqual({
      name: "Hiring leads",
      columns: [
        { label: "Company", type: "text" },
        { label: "Link", type: "url" },
      ],
    });
  });

  it("puts the name's and each column's refusal by its box, anything else in the footer", () => {
    expect(
      splitNewSignalRefusal({ name: "Taken.", "columns[1].label": "Too long.", columns: "Two named alike." }, "x"),
    ).toEqual({
      fields: { name: "Taken.", "columns[1].label": "Too long.", columns: "Two named alike." },
      footer: "",
    });
    // A row part the drawer has no box for (its type, the row itself) goes to
    // the footer, never nowhere. FAILS (an empty footer, a save that seems to
    // do nothing) if every "columns..." key counts as shown.
    expect(splitNewSignalRefusal({ "columns[0].type": "Input should be 'text', ..." }, "x")).toEqual({
      fields: {},
      footer: "Input should be 'text', ...",
    });
    expect(splitNewSignalRefusal({ "columns[1]": "Bad row." }, "x").footer).toBe("Bad row.");
    expect(splitNewSignalRefusal({}, "OpenBower refused the signal.")).toEqual({
      fields: {},
      footer: "OpenBower refused the signal.",
    });
  });

  it("says a create OpenBower didn't answer may have made the signal", () => {
    // FAILS (a plain "try again", which could make a second one) without its own line.
    expect(createFooterOf({ httpStatus: 502 }, "Something went wrong.")).toBe(MAYBE_MADE);
    // This server failing after the make, or no answer in time: the request went out.
    expect(createFooterOf({ httpStatus: 500 }, "Something went wrong.")).toBe(MAYBE_MADE);
    expect(createFooterOf({ reason: "unreachable" }, "Could not reach the server.")).toBe(MAYBE_MADE);
    expect(createFooterOf({ httpStatus: 409 }, "Connect OpenBower.")).toBe("Connect OpenBower.");
  });

  it("offers every column type the contract has, by its name", () => {
    expect(COLUMN_TYPE_OPTIONS.map((option) => option.label)).toEqual([
      "Text",
      "Number",
      "URL",
      "Date and time",
      "Date",
    ]);
  });

  it("caps the columns where the contract does", () => {
    const columns = (count: number) => Array.from({ length: count }, (_, n) => ({ label: `C${n}`, type: "text" }));
    // FAILS if the server's cap moves and the drawer's doesn't.
    expect(OpenBowerSignalCreateSchema.safeParse({ name: "X", columns: columns(COLUMNS_MAX) }).success).toBe(true);
    expect(OpenBowerSignalCreateSchema.safeParse({ name: "X", columns: columns(COLUMNS_MAX + 1) }).success).toBe(false);
  });

  it("says a refused connection in the footer with where to fix it, never its codes as fields", () => {
    // The server's coded 409, as the request funnel hands it over.
    const body = {
      error: "connection_reconnect",
      kind: "openbower",
      connection_id: "01CONN",
      fields: ["api_key"],
      detail: "The saved API key can't be used anymore. Enter it again.",
    };
    const failure = { code: body.error, message: body.detail, body, httpStatus: 409 };
    // What the field split alone would show: the reason this refusal never goes through it.
    expect(splitNewSignalRefusal(fieldErrors(failure.body), failure.message).footer).toBe("openbower");
    expect(connectionRefusalOf(failure)).toBe(
      "The saved API key can't be used anymore. Enter it again. Open Manage on this page.",
    );
    expect(connectionRefusalOf({ code: "connection_missing", message: "OpenBower isn't connected" })).toBe(
      "OpenBower isn't connected anymore. Connect it on this page, then create the signal.",
    );
    // Any other refusal goes the usual way.
    expect(connectionRefusalOf({ code: "client_outdated", message: "x" })).toBeNull();
    expect(connectionRefusalOf({ message: "Something went wrong." })).toBeNull();
  });
});
