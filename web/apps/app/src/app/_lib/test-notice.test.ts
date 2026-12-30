// What a test or a check got back, as its notification.
import { describe, expect, it } from "vitest";
import type { ConnectionCheckResponse, StepTestResponse, WebhookTestResponse } from "@magpie/schema";
import { ERROR_TOAST_MS } from "@magpie/ui";

import { checkNotice, testNotice } from "./test-notice";

function step(answer: Partial<StepTestResponse>): StepTestResponse {
  return { ok: true, http_status: null, error: null, duration_ms: 0, accepted: null, detail: null, missing: [], went_empty: [], ...answer };
}

describe("a test's notification", () => {
  it("says how many rows OpenBower took, and the facts small", () => {
    expect(testNotice(step({ http_status: 202, accepted: 1, duration_ms: 180 }))).toEqual({
      title: "Test sent: 1 row added",
      body: undefined,
      meta: "HTTP 202 | 180 ms",
    });
    expect(testNotice(step({ http_status: 202, accepted: 3, duration_ms: 90 })).title).toBe("Test sent: 3 rows added");
  });

  it("says a refusal in the step's words and the receiver's, a line each, as an error", () => {
    const refused = step({
      ok: false,
      http_status: 413,
      error: "OpenBower refused the rows.",
      detail: "The push is over 4 MiB.",
      duration_ms: 94,
    });
    expect(testNotice(refused)).toEqual({
      title: "Test failed",
      body: "OpenBower refused the rows.\nThe push is over 4 MiB.",
      meta: "HTTP 413 | 94 ms",
      isError: true,
    });
  });

  it("says which inputs from another step went out empty in the server's words, and stays as long as an error", () => {
    const said = "c_company went out empty: Step 1 (extract) fills it when the watch runs.";
    const landed = testNotice(step({ http_status: 202, accepted: 1, duration_ms: 80, went_empty: [said] }));
    expect(landed).toEqual({
      title: "Test sent: 1 row added",
      body: said,
      meta: "HTTP 202 | 80 ms",
      duration: ERROR_TOAST_MS,
    });
  });

  it("says Settings' test by its status, and nothing it didn't do", () => {
    const settings: WebhookTestResponse = { ok: false, http_status: null, error: "Couldn't reach it.", duration_ms: 3000 };
    expect(testNotice(settings)).toEqual({ title: "Test failed", body: "Couldn't reach it.", meta: "3,000 ms", isError: true });
    const sent: WebhookTestResponse = { ok: true, http_status: 200, error: null, duration_ms: 140 };
    expect(testNotice(sent)).toEqual({ title: "Test sent", body: undefined, meta: "HTTP 200 | 140 ms" });
  });

  it("says the time whenever it went out, even under a millisecond", () => {
    expect(testNotice(step({ http_status: 202, accepted: 1, duration_ms: 0 })).meta).toBe("HTTP 202 | 0 ms");
  });

  it("leaves out the time when nothing went out", () => {
    const gone = step({ ok: false, error: "The saved OpenBower signal this step sends to is gone; pick another in the step." });
    expect(testNotice(gone).meta).toBeUndefined();
  });
});

describe("a check's notification", () => {
  const failed: ConnectionCheckResponse = { ok: false, answered: true, error: "That key isn't valid.", field: "api_key", duration_ms: 210, answers_at: null, workspace: null, workspace_id: null };

  const works: ConnectionCheckResponse = { ok: true, answered: true, error: null, field: null, duration_ms: 180, answers_at: null, workspace: null, workspace_id: null };

  it("says the key works, and how long the check took", () => {
    expect(checkNotice(works, { saidUnderField: false })).toEqual({ title: "Key works", meta: "180 ms" });
  });

  it("names the workspace a check reached, before how long it took", () => {
    expect(checkNotice({ ...works, workspace: "Acme" }, { saidUnderField: false })).toEqual({
      title: "Key works",
      meta: "Acme | 180 ms",
    });
  });

  it("leaves a failure about a setting to its box, else says it", () => {
    expect(checkNotice(failed, { saidUnderField: true })).toEqual({
      title: "Check failed",
      body: undefined,
      meta: "210 ms",
      isError: true,
    });
    expect(checkNotice(failed, { saidUnderField: false }).body).toBe("That key isn't valid.");
  });
});
