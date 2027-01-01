/** What a test or a check got back, as the notification that says it (a
 * step's or Settings' Send test, a connection's Check key): a title that
 * says how it went, then a line per reason (the step's words, the receiver's,
 * the inputs from other steps a test sent empty, in the server's words), then
 * the facts ("HTTP 400 | 94 ms"), as the CLI says them. A failure, or a test
 * sent with a reason to read, stays as long as an error. */

import type { ConnectionCheckResponse, StepTestResponse, WebhookTestResponse } from "@magpie/schema";
import { ERROR_TOAST_MS, formatCount, type NotifyOptions } from "@magpie/ui";

/** A test's answer: Settings' (`WebhookTestResponse`), or a step's, which
 * adds what the receiver said; read here as the step's, whose additions
 * Settings' leaves out. */
type TestAnswer = WebhookTestResponse | StepTestResponse;
type ReadAnswer = WebhookTestResponse & Partial<Pick<StepTestResponse, "accepted" | "detail" | "went_empty">>;

/** "HTTP 400 | 94 ms": the status when one came back, how long when it went
 * out (an answer, or any time spent). */
function facts(httpStatus: number | null | undefined, durationMs: number): string | undefined {
  const wentOut = httpStatus != null || durationMs > 0;
  const parts = [httpStatus != null ? `HTTP ${httpStatus}` : "", wentOut ? `${formatCount(durationMs)} ms` : ""];
  return parts.filter(Boolean).join(" | ") || undefined;
}

function rowsAdded(accepted: number): string {
  return accepted === 1 ? "1 row added" : `${formatCount(accepted)} rows added`;
}

export function testNotice(answer: TestAnswer): NotifyOptions {
  const result: ReadAnswer = answer;
  const reasons = [result.ok ? "" : (result.error ?? ""), result.detail ?? "", ...(result.went_empty ?? [])].filter(
    Boolean,
  );
  const body = reasons.join("\n") || undefined;
  const meta = facts(result.http_status, result.duration_ms);
  if (!result.ok) return { title: "Test failed", body, meta, isError: true };
  const title = result.accepted != null ? `Test sent: ${rowsAdded(result.accepted)}` : "Test sent";
  return body ? { title, body, meta, duration: ERROR_TOAST_MS } : { title, body, meta };
}

/** How a check went, as a notification's title. */
export const CHECK_WORDS = { KEY_WORKS: "Key works", CONNECTION_WORKS: "Connection works", FAILED: "Check failed" } as const;

/** The setting a failed check is about, when the form shows a box for it
 * (`shown`, the fields on screen) and the check said why; null otherwise,
 * so its words go in the notification. */
export function checkedFieldOf(result: ConnectionCheckResponse, shown: readonly string[]): string | null {
  return !result.ok && result.error && result.field && shown.includes(result.field) ? result.field : null;
}

/** A connection's Check key (Check connection: `worked` "Connection works"),
 * the facts led by the account it reached when its kind's check says one
 * (`account`, a Slack workspace: "Acme | 212 ms"). A failure about a setting
 * the form shows is said under its box too (`saidUnderField`), so the
 * notification only says the check failed. */
export function checkNotice(
  result: ConnectionCheckResponse,
  {
    saidUnderField,
    worked = CHECK_WORDS.KEY_WORKS,
    account = null,
  }: { saidUnderField: boolean; worked?: string; account?: string | null },
): NotifyOptions {
  const meta = [account ?? "", facts(null, result.duration_ms) ?? ""].filter(Boolean).join(" | ") || undefined;
  if (result.ok) return { title: worked, meta };
  const body = saidUnderField ? undefined : (result.error ?? undefined);
  return { title: CHECK_WORDS.FAILED, body, meta, isError: true };
}
