// safeNext: a `?next=` value may only ever lead to a path on this origin.
import { describe, expect, it } from "vitest";

import { ADD_ASK, safeNext, stepRunsParams, apiRoutes, webRoutes } from "./routes";

const ORIGIN = "http://localhost:3001";

describe("safeNext", () => {
  it.each([
    ["/feeds", "/feeds"],
    ["/feeds?tab=1#top", "/feeds?tab=1#top"],
    ["/", "/"],
    ["/logout-help", "/logout-help"],
  ])("keeps the same-origin path %j", (next, expected) => {
    expect(safeNext(next)).toBe(expected);
  });

  it.each([
    ["//evil.com"],
    ["/\\evil.com"],
    ["/\t/evil.com"],
    ["/\n/evil.com"],
    ["/\r/evil.com"],
    ["https://evil.com"],
    ["javascript:alert(1)"],
    ["evil.com"],
    [""],
    ["/logout"],
    ["/logout?x=1"],
    ["/logout/x"],
  ])("falls back for %j", (next) => {
    expect(safeNext(next)).toBe("/");
  });

  it("never yields a value the browser resolves off-origin", () => {
    const hostile = ["/\t/evil.com", "/\\\\evil.com", "/%09/evil.com", "/ /evil.com", "/\u0000/evil.com"];
    for (const next of hostile) {
      expect(new URL(safeNext(next), ORIGIN).origin).toBe(ORIGIN);
    }
  });
});

describe("a step's runs and tabs", () => {
  it("sends an outcome tab's filter as the run list's params", () => {
    expect(stepRunsParams()).toEqual({ limit: "50" });
    expect(
      stepRunsParams({ state: ["failed", "errored"], finished: true, completed_since: "2026-12-01T10:00:00Z" }),
    ).toEqual({ limit: "50", state: "failed,errored", finished: "true", completed_since: "2026-12-01T10:00:00Z" });
    expect(stepRunsParams({ state: ["pending"], finished: false })).toEqual({ limit: "50", state: "pending", finished: "false" });
    expect(stepRunsParams({ completed_since: "7d" })).toEqual({ limit: "50", completed_since: "7d" });
    expect(stepRunsParams({ completed_since: "2026-12-07T00:00:00Z", completed_until: "2026-12-08T00:00:00Z" })).toEqual({
      limit: "50",
      completed_since: "2026-12-07T00:00:00Z",
      completed_until: "2026-12-08T00:00:00Z",
    });
  });

  it("links a step's page, on a tab when given", () => {
    expect(webRoutes.watchStep("w1", "s1")).toBe("/watches/w1/steps/s1");
    expect(webRoutes.watchStep("w1", "s1", { outcome: "gated" })).toBe("/watches/w1/steps/s1?outcome=gated");
    expect(webRoutes.watchStep("w1", "s1", { outcome: "done", since: "7d" })).toBe(
      "/watches/w1/steps/s1?outcome=done&since=7d",
    );
    expect(webRoutes.watchStep("w1", "s1", { outcome: undefined })).toBe("/watches/w1/steps/s1");
  });

  it("asks a watch's summary for a range, or none for the default", () => {
    expect(apiRoutes.watches.summary("w1")).toBe("/v1/watches/w1/summary");
    expect(apiRoutes.watches.summary("w1", { since: "36h" })).toBe("/v1/watches/w1/summary?completed_since=36h");
    expect(
      apiRoutes.watches.summary("w1", { since: "2026-12-01T00:00:00.000Z", until: "2026-12-08T00:00:00.000Z" }),
    ).toBe(
      "/v1/watches/w1/summary?completed_since=2026-12-01T00%3A00%3A00.000Z&completed_until=2026-12-08T00%3A00%3A00.000Z",
    );
  });
});

describe("Activity's links that open something", () => {
  it("opens Feeds and Watches with their New drawer, and a watch ready to add or start", () => {
    expect(webRoutes.feedsNew).toBe("/feeds?new=1");
    expect(webRoutes.watchesNew).toBe("/watches?new=1");
    expect(webRoutes.watchAdd("w 1", ADD_ASK.DELIVERY)).toBe("/watches/w%201?add=delivery");
    expect(webRoutes.watchAdd("w1", ADD_ASK.STEP)).toBe("/watches/w1?add=step");
    expect(webRoutes.watchStart("w1")).toBe("/watches/w1?start=1");
  });
});

describe("Settings' links from a step", () => {
  it("opens Settings | Webhooks on a new webhook, or on one webhook's Edit drawer", () => {
    expect(webRoutes.settingsWebhooksNew).toBe("/settings/webhooks?new=1");
    expect(webRoutes.settingsWebhookEdit("01MA0N93RJQ75YWR940K79F7QG")).toBe("/settings/webhooks?edit=01MA0N93RJQ75YWR940K79F7QG");
  });

  it("opens a connection kind's Settings page, on a new one or on one's Edit drawer", () => {
    expect(webRoutes.settingsConnections("slack")).toBe("/settings/slack");
    expect(webRoutes.settingsConnectionsNew("llm")).toBe("/settings/llm?new=1");
    expect(webRoutes.settingsConnectionEdit("llm", "01MA0N93RJQ75YWR940K79F7QG")).toBe(
      "/settings/llm?edit=01MA0N93RJQ75YWR940K79F7QG",
    );
  });
});
