"use client";

import type { WebhookTestResponse } from "@magpie/schema";
import { MetaLine, STATUS_TONE, StatusDot, formatCount } from "@magpie/ui";

/** What a test got back, one line: "Test sent | HTTP 200 | 140 ms", or
 * "Test failed" with the status or what went wrong. */
export function TestResult({ result }: { result: WebhookTestResponse }) {
  return (
    <MetaLine
      items={[
        {
          key: "outcome",
          content: (
            <StatusDot
              label={result.ok ? "Test sent" : "Test failed"}
              tone={result.ok ? STATUS_TONE.POSITIVE : STATUS_TONE.DANGER}
            />
          ),
        },
        ...(result.http_status != null ? [{ key: "status", content: `HTTP ${result.http_status}` }] : []),
        ...(result.error ? [{ key: "error", content: result.error }] : []),
        { key: "duration", content: `${formatCount(result.duration_ms)} ms` },
      ]}
    />
  );
}
