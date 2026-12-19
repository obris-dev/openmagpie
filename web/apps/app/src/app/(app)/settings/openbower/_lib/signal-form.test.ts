// A saved signal's form: what it starts from, what it sends, what Import
// and Save need, which edits clear which messages, a refusal split by field.
import { describe, expect, it } from "vitest";

import {
  OPENBOWER_DOWN,
  SIGNAL_FIELD,
  checkSignalForm,
  columnTypeLabel,
  editedSignalFields,
  refreshOutcome,
  footerOf,
  signalEditOf,
  signalFormOf,
  signalWriteOf,
  signalRefusalOf,
  splitSignalRefusal,
} from "./signal-form";

const SAVED = {
  id: "s1",
  name: "Hiring leads",
  external_id: "01SIGNAL",
  webhook_url: "https://api.openbower.example.com/***",
  columns: [],
  user_id: "u1",
  created_at: null,
};

describe("signal form", () => {
  it("starts an edit from the saved name and the masked URL, and sends only what changed", () => {
    const values = signalFormOf(SAVED);
    expect(values).toEqual({
      name: "Hiring leads",
      webhookUrl: SAVED.webhook_url,
    });
    // FAILS (the stand-in sent back as a URL) if an unchanged URL goes out.
    expect(signalEditOf({ ...values, name: " Pipeline " }, SAVED)).toEqual({
      name: "Pipeline",
    });
    expect(signalEditOf({ ...values, webhookUrl: "https://h/v1/signals/x/ingest/t" }, SAVED)).toEqual({
      webhook_url: "https://h/v1/signals/x/ingest/t",
    });
    expect(signalEditOf(values, SAVED)).toBeNull();
  });

  it("sends an import's name and URL as typed", () => {
    expect(signalWriteOf({ name: " Leads ", webhookUrl: " https://h/x " })).toEqual({
      name: "Leads",
      webhook_url: "https://h/x",
    });
  });

  it("needs a URL and a name, in the drawer's order, so the focus goes to the first empty box", () => {
    expect(checkSignalForm(signalFormOf()).required).toEqual([SIGNAL_FIELD.URL, SIGNAL_FIELD.NAME]);
    expect(checkSignalForm({ name: "x", webhookUrl: "https://h/x" }).required).toEqual([]);
  });

  it("clears only the edited setting's message", () => {
    const before = signalFormOf(SAVED);
    expect(editedSignalFields(before, { ...before, name: "New" })).toEqual([SIGNAL_FIELD.NAME]);
    expect(editedSignalFields(before, { ...before, webhookUrl: "https://h/x" })).toEqual([SIGNAL_FIELD.URL]);
  });

  it("puts each setting's refusal under its box and anything else in the footer", () => {
    expect(splitSignalRefusal({ webhook_url: "No.", name: "Taken." }, "Bad request")).toEqual({
      fields: { webhook_url: "No.", name: "Taken." },
      footer: "",
    });
    expect(splitSignalRefusal({}, "Something went wrong.")).toEqual({
      fields: {},
      footer: "Something went wrong.",
    });
  });

  it("says OpenBower didn't answer for the server's 502, and anything else as it was said", () => {
    // FAILS (the general "Something went wrong") without the 502's own line.
    expect(footerOf({ httpStatus: 502 }, "Something went wrong.")).toBe(OPENBOWER_DOWN);
    expect(footerOf({ httpStatus: 500 }, "Something went wrong.")).toBe("Something went wrong.");
    expect(footerOf({}, "Could not reach the server.")).toBe("Could not reach the server.");
  });

  it("puts a refused saved URL under the URL box, not the general line in the footer", () => {
    // A refresh whose saved URL stopped working: the server's 400 is keyed
    // by field, with no detail. FAILS ("Something went wrong") if only the
    // request's message is read.
    const said = "OpenBower refused the webhook URL (404).";
    expect(
      signalRefusalOf({ body: { webhook_url: [said] }, message: "Something went wrong.", httpStatus: 400 }),
    ).toEqual({ fields: { webhook_url: said }, footer: "" });
    expect(signalRefusalOf({ message: "Something went wrong.", httpStatus: 502 })).toEqual({
      fields: {},
      footer: OPENBOWER_DOWN,
    });
  });

  it("says what a refresh found: up to date, or how many columns changed", () => {
    const company = { key: "c1", label: "Company", type: "text" };
    expect(refreshOutcome([company], [company])).toBe("Columns are up to date.");
    expect(refreshOutcome([company], [{ ...company, label: "Firm" }])).toBe("1 column changed.");
    expect(refreshOutcome([company], [{ key: "c2", label: "Role", type: "text" }])).toBe("2 columns changed.");
  });

  it("names OpenBower's column types, and one it adds later as OpenBower says it", () => {
    expect(columnTypeLabel("url")).toBe("URL");
    expect(columnTypeLabel("rating")).toBe("rating");
  });
});
