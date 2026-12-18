"use client";

import type { WebhookTestResponse } from "@magpie/schema";

import { ResultLine } from "../result-line";

/** What a test got back, one line: "Test sent | HTTP 200 | 140 ms", or
 * "Test failed" with the status or what went wrong. */
export function TestResult({ result }: { result: WebhookTestResponse }) {
  return (
    <ResultLine
      ok={result.ok}
      okLabel="Test sent"
      failLabel="Test failed"
      parts={[...(result.http_status != null ? [`HTTP ${result.http_status}`] : []), ...(result.error ? [result.error] : [])]}
      durationMs={result.duration_ms}
    />
  );
}
