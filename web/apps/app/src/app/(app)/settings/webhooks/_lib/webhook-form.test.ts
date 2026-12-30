import { describe, expect, it } from "vitest";

import { MASKED } from "@/app/_lib/masked";
import { AUTH_KIND, AUTH_PATH } from "@/app/_lib/webhook-target";

import { SETTINGS_AREAS, isWithin, settingsSections } from "../../_lib/settings-areas";
import {
  NAME_FIELD,
  checkWebhookForm,
  checkWebhookTarget,
  editedFields,
  emptyWebhookForm,
  splitRefusal,
  webhookFormOf,
  webhookTestOf,
  webhookWriteOf,
} from "./webhook-form";

const SAVED = {
  id: "w1",
  name: "Hiring alerts",
  url: "https://hooks.example.com/***",
  method: "POST" as const,
  headers: { "X-Team": MASKED },
  auth: { kind: "bearer" as const, token: MASKED },
  user_id: "u1",
  created_at: null,
};

describe("a saved webhook's form", () => {
  it("asks a new one for a name and a URL", () => {
    expect(checkWebhookForm(emptyWebhookForm()).required).toEqual([NAME_FIELD, "url"]);
  });

  it("sends back what it was shown, so the server keeps the saved URL and secrets", () => {
    const values = webhookFormOf(SAVED);
    expect(checkWebhookForm(values)).toEqual({ required: [], problems: {} });
    expect(webhookWriteOf(values)).toEqual({
      name: "Hiring alerts",
      url: SAVED.url,
      method: "POST",
      headers: { "X-Team": MASKED },
      auth: { kind: "bearer", token: MASKED },
    });
  });

  it("holds the target to a step's own rules (a host change asks for the token again)", () => {
    const moved = { ...webhookFormOf(SAVED), url: "https://elsewhere.example.net/in" };
    expect(checkWebhookForm(moved).problems[AUTH_PATH.TOKEN]).toBe("The URL changed where it sends: enter the token again.");
    expect(webhookFormOf(SAVED).auth.kind).toBe(AUTH_KIND.BEARER);
  });

  it("puts a refusal under the field it names, anything else in the footer", () => {
    const shown = { [NAME_FIELD]: "taken", url: "bad", [AUTH_PATH.PASSWORD]: "empty", "headers.X-Team": "bad", headers: "too many" };
    expect(splitRefusal({ ...shown, webhook_id: "unknown", other: "later" }, "Refused")).toEqual({ fields: shown, footer: "unknown" });
    // Every message has a field: no footer line. None named: the response's own.
    expect(splitRefusal({ url: "bad" }, "Refused").footer).toBe("");
    expect(splitRefusal({}, "Refused")).toEqual({ fields: {}, footer: "Refused" });
  });

  it("tests the target alone: no name needed or sent", () => {
    const unnamed = { ...emptyWebhookForm(), url: "https://hooks.example.com/in" };
    expect(checkWebhookTarget(unnamed)).toEqual({ required: [], problems: {} });
    expect(checkWebhookForm(unnamed).required).toEqual([NAME_FIELD]);
    expect(webhookTestOf({ ...webhookFormOf(SAVED), name: "Ignored" }, "w1")).toEqual({
      url: SAVED.url,
      method: "POST",
      headers: { "X-Team": MASKED },
      auth: { kind: "bearer", token: MASKED },
      webhook_id: "w1",
    });
  });

  it("names the fields an edit changed, so only their server messages clear", () => {
    const before = webhookFormOf(SAVED);
    expect(editedFields(before, { ...before, name: "Renamed" })).toEqual([NAME_FIELD]);
    expect(editedFields(before, { ...before, url: "https://hooks.example.com/new", headers: [] })).toEqual(["url", "headers"]);
    expect(editedFields(before, before)).toEqual([]);
  });
});

describe("Settings' sidebar", () => {
  it("lists every area under its group, the current one marked", () => {
    const sections = settingsSections(SETTINGS_AREAS[0]!.href);
    expect(sections.map((section) => section.heading)).toEqual(["LLM", "Sending"]);
    expect(sections.map((section) => section.items.map((item) => [item.name, item.current]))).toEqual([
      [["Connections", true]],
      [
        ["Webhooks", false],
        ["Slack", false],
        ["OpenBower", false],
      ],
    ]);
  });

  it("is shown on Settings' pages and no other", () => {
    expect(["/settings", "/settings/webhooks", "/settingsx", "/feeds"].map((path) => isWithin(path, "/settings"))).toEqual([
      true,
      true,
      false,
      false,
    ]);
  });
});
