"use client";

import { useId, useState } from "react";
import { RESULT, feedActions, fieldErrors } from "@magpie/api-utils";
import type { SourceSeekResult } from "@magpie/schema";
import { Button, Dialog, FormField, Input, LocalTime, Select, TIME_FORMAT, formatCount, useNotification } from "@magpie/ui";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";

// Where a polling position can move to: the server's keywords (resolved on its
// clock), or a duration back from now.
const SEEK_TO = {
  NOW: "now",
  TODAY: "today",
  YESTERDAY: "yesterday",
  THIS_WEEK: "this-week",
  OLDEST: "oldest",
  AGO: "ago",
} as const;
type SeekTo = (typeof SEEK_TO)[keyof typeof SEEK_TO];

const SEEK_LABEL: Record<SeekTo, string> = {
  [SEEK_TO.NOW]: "Now: skip everything posted so far",
  [SEEK_TO.TODAY]: "Start of today (UTC)",
  [SEEK_TO.YESTERDAY]: "Start of yesterday (UTC)",
  [SEEK_TO.THIS_WEEK]: "Start of this week (UTC)",
  [SEEK_TO.OLDEST]: "As far back as the feed keeps items",
  [SEEK_TO.AGO]: "A time ago…",
};
const DURATION = /^\d+[smhdw]$/;

/** What moving a source's polling position is for, and what the next poll
 * does after: forward skips posts (nothing between is fetched), back
 * re-fetches them (ones already collected aren't duplicated). */
export type SeekTarget = { kind: "feed"; feedId: string; count: number } | { kind: "source"; sourceId: string; display: string };

function tally(result: SourceSeekResult): string {
  const parts = [];
  if (result.advanced) parts.push(`${formatCount(result.advanced)} forward`);
  if (result.rewound) parts.push(`${formatCount(result.rewound)} back`);
  if (result.unchanged) parts.push(`${formatCount(result.unchanged)} already there`);
  return parts.join(" | ") || "Nothing to move";
}

/** Move where polling picks up, for one source or all of a feed's: pick a
 * point, preview what moves which way, then move. */
export function SeekDialog({ target, open, onClose }: { target: SeekTarget; open: boolean; onClose: () => void }) {
  const id = useId();
  const notify = useNotification();
  const [to, setTo] = useState<SeekTo>(SEEK_TO.TODAY);
  const [ago, setAgo] = useState("24h");
  const [preview, setPreview] = useState<SourceSeekResult | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const value = to === SEEK_TO.AGO ? ago.trim().toLowerCase() : to;
  const agoProblem = to === SEEK_TO.AGO && !DURATION.test(value) ? "Write it as a number and a unit: 30m, 6h, 2d, 1w." : "";

  function close() {
    setPreview(null);
    setError("");
    onClose();
  }

  async function run(dryRun: boolean) {
    setBusy(true);
    setError("");
    const res =
      target.kind === "feed"
        ? await feedActions.seekFeed(target.feedId, value, { dryRun })
        : await feedActions.seekSource(target.sourceId, value, { dryRun });
    setBusy(false);
    if (redirectIfUnauthenticated(res)) return;
    if (res.status !== RESULT.OK) {
      setPreview(null);
      // A refused target is keyed under `to` (e.g. older than the feed keeps items).
      setError(fieldErrors(res.body).to ?? res.message);
      return;
    }
    if (dryRun) {
      setPreview(res.data);
      return;
    }
    notify({ title: "Polling position moved", body: tally(res.data) });
    close();
  }

  const subject = target.kind === "feed" ? `all ${formatCount(target.count)} sources` : target.display;
  return (
    <Dialog
      open={open}
      onClose={busy ? () => {} : close}
      title="Move polling position"
      description={`Where polling picks up next for ${subject}.`}
      footer={
        <>
          <Button variant="outline" onClick={close} disabled={busy}>
            Cancel
          </Button>
          {preview ? (
            <Button loading={busy} onClick={() => void run(false)}>
              {busy ? "Moving…" : "Move"}
            </Button>
          ) : (
            <Button loading={busy} disabled={Boolean(agoProblem)} onClick={() => void run(true)}>
              {busy ? "Checking…" : "Preview"}
            </Button>
          )}
        </>
      }
    >
      <div className="space-y-4">
        <FormField label="Move to" htmlFor={`${id}-to`}>
          <Select
            id={`${id}-to`}
            value={to}
            onChange={(event) => {
              setTo(event.target.value as SeekTo);
              setPreview(null);
            }}
          >
            {Object.values(SEEK_TO).map((option) => (
              <option key={option} value={option}>
                {SEEK_LABEL[option]}
              </option>
            ))}
          </Select>
        </FormField>
        {to === SEEK_TO.AGO && (
          <FormField label="How long ago" htmlFor={`${id}-ago`} error={agoProblem}>
            <Input
              id={`${id}-ago`}
              value={ago}
              invalid={Boolean(agoProblem)}
              onChange={(event) => {
                setAgo(event.target.value);
                setPreview(null);
              }}
            />
          </FormField>
        )}
        <p className="text-sm text-muted">
          Moving forward skips what was posted in between. Moving back fetches it again on the next poll; posts already
          collected aren&apos;t duplicated.
        </p>
        {preview && (
          <p className="text-sm text-foreground" aria-live="polite">
            To <LocalTime iso={preview.to} format={TIME_FORMAT.MINUTE} />: {tally(preview)}.
          </p>
        )}
        {error && (
          <p role="alert" className="text-sm text-danger">
            {error}
          </p>
        )}
      </div>
    </Dialog>
  );
}
