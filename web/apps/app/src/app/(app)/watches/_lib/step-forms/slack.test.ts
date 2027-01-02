import { describe, expect, it } from "vitest";
import { SlackConfigSchema, SlackFieldSchema } from "@magpie/schema";

import { RECIPIENT_KIND } from "../slack-recipient";
import {
  FIELD_NAME_MAX,
  SLACK_FIELD,
  SLACK_FIELDS_MAX,
  SLACK_FORM,
  SLACK_MESSAGE_MAX,
  SLACK_ROWS,
  editRefusal,
  inputRow,
  rowErrorOf,
  stepFieldErrors,
  type SlackValues,
} from ".";

/** A saved step as the server sends it back. */
const SAVED = {
  connection_id: "c1",
  recipient: { kind: "channel", id: "C0123ABCD", name: "alerts" },
  message: "New posts",
  fields: [
    { label: "Points", input: "score" },
    { label: "Company", input: { step: "s1", field: "company" } },
  ],
  delivery: "instant",
  digest_interval_seconds: 0,
  later_setting: true,
};

const filled = (values: Partial<SlackValues>): SlackValues => ({
  ...SLACK_FORM.empty(),
  connectionId: "c1",
  recipient: { kind: RECIPIENT_KIND.USER, id: "U0123ABCD", name: "Ada" },
  ...values,
});

describe("a new Slack step", () => {
  it("starts with no lines, in batches every 15 minutes, and asks for a connection and who to post to", () => {
    const values = SLACK_FORM.empty();
    expect(values.rows).toEqual([]);
    expect(values.delivery).toBe("digest");
    expect(SLACK_FORM.check(values)).toEqual({
      required: [SLACK_FIELD.CONNECTION_ID, SLACK_FIELD.RECIPIENT],
      problems: {},
    });
  });

  it("sends the recipient as the contract has it, no other key", () => {
    const config = SLACK_FORM.toConfig(filled({ message: "  Heads up  " }));
    expect(config).toEqual({
      connection_id: "c1",
      recipient: { kind: "user", id: "U0123ABCD", name: "Ada" },
      message: "Heads up",
      fields: [],
      delivery: "digest",
      digest_interval_seconds: 900,
    });
    expect(SlackConfigSchema.safeParse(config).success).toBe(true);
  });

  it("would be refused by the contract with a listed person's other keys in the recipient", () => {
    const spread = { ...SLACK_FORM.toConfig(filled({})), recipient: { kind: "user", id: "U0123ABCD", real_name: "Ada L" } };
    expect(SlackConfigSchema.safeParse(spread).success).toBe(false);
  });

  it("isn't saved before a connection and a recipient are picked", () => {
    expect(() => SLACK_FORM.toConfig(filled({ recipient: null }))).toThrow();
  });
});

describe("a saved Slack step", () => {
  it("opens as saved and saves back the same, keeping what the form doesn't show", () => {
    const values = SLACK_FORM.fromConfig(SAVED);
    expect(values.connectionId).toBe("c1");
    expect(values.recipient).toEqual({ kind: "channel", id: "C0123ABCD", name: "alerts" });
    expect(values.rows.map((row) => row.name)).toEqual(["Points", "Company"]);
    expect(SLACK_FORM.toConfig(values, SAVED)).toEqual(SAVED);
  });

  it("keeps a label saved with spaces around it while it's left as it was", () => {
    const spaced = { ...SAVED, fields: [{ label: " Points ", input: "score" }] };
    const values = SLACK_FORM.fromConfig(spaced);
    expect(SLACK_FORM.toConfig(values, spaced).fields).toEqual([{ label: " Points ", input: "score" }]);
    const edited = { ...values, rows: [{ ...values.rows[0]!, name: " Score " }] };
    expect(SLACK_FORM.toConfig(edited, spaced).fields).toEqual([{ label: "Score", input: "score" }]);
  });

  it("names what it can't show: a recipient or a line the contract doesn't read", () => {
    expect(SLACK_FORM.unreadable!(SAVED)).toEqual([]);
    const odd = { ...SAVED, recipient: { kind: "team", id: "T1" }, fields: [{ label: "x" }] };
    expect(SLACK_FORM.unreadable!(odd)).toEqual(["What each card shows", "Post to"]);
    expect(editRefusal(true, odd, SLACK_FORM.unreadable!)).toContain("Post to");
  });
});

describe("a Slack step's checks", () => {
  it("holds a card's lines to a label each, none alike", () => {
    const rows = [inputRow("score", "Points"), inputRow("title", " "), inputRow("url", "Points")];
    expect(SLACK_FORM.check(filled({ rows }))).toEqual({
      required: ["fields[1].label"],
      problems: { "fields[2].label": "Another line has this label." },
    });
  });

  it("keeps the message and the lines to the contract's bounds", () => {
    const rows = Array.from({ length: SLACK_FIELDS_MAX + 1 }, (_, at) => inputRow("score", `Line ${at}`));
    expect(SLACK_FORM.check(filled({ rows })).problems).toHaveProperty(SLACK_FIELD.FIELDS);
    // The bounds are the contract's (the message's box takes no more than its bound).
    const config = (values: Partial<SlackValues>) => SLACK_FORM.toConfig(filled(values));
    expect(SlackConfigSchema.safeParse(config({ message: "x".repeat(SLACK_MESSAGE_MAX) })).success).toBe(true);
    expect(SlackConfigSchema.safeParse(config({ message: "x".repeat(SLACK_MESSAGE_MAX + 1) })).success).toBe(false);
    expect(SlackConfigSchema.safeParse(config({ rows: rows.slice(0, SLACK_FIELDS_MAX) })).success).toBe(true);
    expect(SlackConfigSchema.safeParse(config({ rows })).success).toBe(false);
    // A label's box takes the contract's longest.
    expect(SlackFieldSchema.safeParse({ label: "x".repeat(FIELD_NAME_MAX), input: "score" }).success).toBe(true);
    expect(SlackFieldSchema.safeParse({ label: "x".repeat(FIELD_NAME_MAX + 1), input: "score" }).success).toBe(false);
  });

  it("shows the server's refusals under Post to and under a line", () => {
    const errors = {
      "config.recipient.user.id": "that's a channel's id: use `kind: channel`",
      "config.fields[1].input": "no step s9 above this one",
    };
    expect(stepFieldErrors(errors, SLACK_FORM.fields, []).fields).toEqual({
      recipient: "that's a channel's id: use `kind: channel`",
      "fields[1].input": "no step s9 above this one",
    });
  });

  it("puts a line's refusal under it, whatever kind of input its path names", () => {
    const row = inputRow({ step: "s1", field: "company" }, "Company");
    const under = (errors: Record<string, string>) => rowErrorOf(errors, SLACK_ROWS, 1, row);
    expect(under({ "fields[1].input": "no step s9 above this one" })).toBe("no step s9 above this one");
    expect(under({ "fields[1].input.step_output.field": "Field required" })).toBe("Field required");
    expect(under({ "fields[1].label": "Too long" })).toBe("Too long");
    expect(under({ "fields[10].input": "another line's" })).toBeUndefined();
  });
});
