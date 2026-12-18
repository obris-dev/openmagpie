"use client";

import { MetaLine, STATUS_TONE, StatusDot, formatCount } from "@magpie/ui";

/** What a test call got back, one line: the outcome as a dot and a word
 * ("Test sent", "Key works" / "Test failed", "Check failed"), what else it
 * said, and how long it took ("| 140 ms"). Send a test's and Check key's. */
export function ResultLine({
  ok,
  okLabel,
  failLabel,
  parts,
  durationMs,
}: {
  ok: boolean;
  okLabel: string;
  failLabel: string;
  /** What else to say, in order, each its own item ("HTTP 200", an error). */
  parts: string[];
  durationMs: number;
}) {
  return (
    <MetaLine
      items={[
        {
          key: "outcome",
          content: <StatusDot label={ok ? okLabel : failLabel} tone={ok ? STATUS_TONE.POSITIVE : STATUS_TONE.DANGER} />,
        },
        ...parts.map((part, index) => ({ key: `part-${index}`, content: part })),
        { key: "duration", content: `${formatCount(durationMs)} ms` },
      ]}
    />
  );
}
