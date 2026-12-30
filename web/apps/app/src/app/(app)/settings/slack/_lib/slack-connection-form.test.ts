import { describe, expect, it } from "vitest";
import type { ConnectionWire } from "@magpie/schema";

import { MASKED } from "@/app/_lib/masked";
import {
  SLACK_API_URL,
  SLACK_FIELD,
  apiChange,
  checkSlackForm,
  editedSlackFields,
  emptySlackForm,
  hasSavedToken,
  slackFormOf,
  slackWriteOf,
  splitSlackRefusal,
} from "./slack-connection-form";

const govslack: ConnectionWire = {
  id: "c1",
  kind: "slack",
  name: "Agency",
  is_default: false,
  user_id: "u1",
  created_at: null,
  updated_at: null,
  settings: { api_url: "https://slack-gov.com/api", bot_token: MASKED },
};

describe("the Slack connection form", () => {
  it("starts on Slack's own API with nothing else filled in", () => {
    expect(emptySlackForm()).toEqual({ name: "", token: "", apiUrl: "https://slack.com/api" });
    expect(SLACK_API_URL).toBe("https://slack.com/api");
  });

  it("sends a saved connection's API address back, so an edit keeps GovSlack", () => {
    const values = slackFormOf(govslack);
    // FAILS (the edit resets it to slack.com) if the saved address isn't read back.
    expect(slackWriteOf(values).settings).toEqual({ api_url: "https://slack-gov.com/api", bot_token: MASKED });
    expect(apiChange(values)).toEqual(["API slack-gov.com"]);
    expect(hasSavedToken(govslack)).toBe(true);
  });

  it("doesn't count Slack's own address, a trailing slash added, as changed", () => {
    expect(apiChange({ ...emptySlackForm(), apiUrl: `${SLACK_API_URL}/` })).toEqual([]);
    expect(apiChange(emptySlackForm())).toEqual([]);
  });

  it("leaves an empty name to the server and trims what's typed", () => {
    const write = slackWriteOf({ name: "  ", token: " xoxb-test-token ", apiUrl: SLACK_API_URL });
    expect(write).toEqual({ kind: "slack", name: null, settings: { bot_token: "xoxb-test-token", api_url: SLACK_API_URL } });
  });

  it("needs a token and an API address first, and an edit its name", () => {
    expect(checkSlackForm(emptySlackForm()).required).toEqual([SLACK_FIELD.TOKEN]);
    expect(checkSlackForm({ name: "", token: MASKED, apiUrl: " " }, { editing: true }).required).toEqual([
      SLACK_FIELD.NAME,
      SLACK_FIELD.API,
    ]);
  });

  it("files a refusal under its box, and anything else in the footer", () => {
    // FAILS (the token's refusal lands in the footer) if bot_token isn't a shown field.
    expect(splitSlackRefusal({ bot_token: "Slack doesn't take this bot token." }, "")).toEqual({
      fields: { bot_token: "Slack doesn't take this bot token." },
      footer: "",
    });
    expect(splitSlackRefusal({}, "It changed meanwhile.")).toEqual({ fields: {}, footer: "It changed meanwhile." });
  });

  it("names the fields an edit changed", () => {
    const before = slackFormOf(govslack);
    expect(editedSlackFields(before, { ...before, token: "xoxb-new" })).toEqual([SLACK_FIELD.TOKEN]);
  });
});
