"use client";

import { useId, useState } from "react";
import { RESULT, feedActions, fieldErrors } from "@magpie/api-utils";
import type { SourceSeekResult } from "@magpie/schema";
import {
  Button,
  Drawer,
  FormActions,
  FormField,
  Input,
  LocalTime,
  Select,
  TIME_FORMAT,
  formatCount,
  useNotification,
} from "@magpie/ui";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { POLL_UNIT, secondsOf, type PollInterval, type PollUnit } from "../_lib/poll-interval";

// Where a resync starts. Day starts are worked out here, in the reader's own
// time zone, and sent as exact times (the server's day keywords mean UTC
// midnight, which isn't anyone's "today"), as is a chosen date and time;
// `now`, `oldest` and a time relative to now mean the same everywhere, so
// they go as the server's own values.
const SEEK_TO = {
  NOW: "now",
  TODAY: "today",
  YESTERDAY: "yesterday",
  THIS_WEEK: "this-week",
  OLDEST: "oldest",
  AGO: "ago",
  AT: "at",
} as const;
type SeekTo = (typeof SEEK_TO)[keyof typeof SEEK_TO];

// How far back each preset reaches at most, in days (the start of this week
// can be up to 7 days ago); a feed that keeps items for less doesn't offer it.
const REACH_DAYS: Partial<Record<SeekTo, number>> = {
  [SEEK_TO.TODAY]: 1,
  [SEEK_TO.YESTERDAY]: 2,
  [SEEK_TO.THIS_WEEK]: 7,
};
// The units a relative time is typed in, as the poll interval's are.
const AGO_UNIT_LABEL: Record<PollUnit, string> = {
  [POLL_UNIT.MINUTES]: "minutes ago",
  [POLL_UNIT.HOURS]: "hours ago",
  [POLL_UNIT.DAYS]: "days ago",
};

const SEEK_LABEL: Record<SeekTo, string> = {
  [SEEK_TO.NOW]: "Now (skip everything posted so far)",
  [SEEK_TO.TODAY]: "The start of today",
  [SEEK_TO.YESTERDAY]: "The start of yesterday",
  [SEEK_TO.THIS_WEEK]: "The start of this week",
  [SEEK_TO.OLDEST]: "As far back as the feed keeps items",
  [SEEK_TO.AGO]: "Hours or days ago…",
  [SEEK_TO.AT]: "A date and time…",
};

/** Local midnight `daysBack` days ago. */
function startOfDay(daysBack: number): Date {
  const day = new Date();
  day.setHours(0, 0, 0, 0);
  day.setDate(day.getDate() - daysBack);
  return day;
}

/** The first day of the reader's week (their locale's, else Monday). */
function weekStartDay(): number {
  try {
    const locale = new Intl.Locale(navigator.language) as Intl.Locale & { getWeekInfo?: () => { firstDay: number } };
    const firstDay = locale.getWeekInfo?.().firstDay;
    if (firstDay) return firstDay % 7; // Intl counts Monday 1 .. Sunday 7; Date counts Sunday 0.
  } catch {
    // An unknown locale falls back to Monday.
  }
  return 1;
}

function startOfWeek(): Date {
  const today = startOfDay(0);
  return startOfDay((today.getDay() - weekStartDay() + 7) % 7);
}

/** "1 day", "30 days". */
function daysOf(days: number): string {
  return `${formatCount(days)} ${days === 1 ? "day" : "days"}`;
}

/** The earliest time a resync can reach: retention back from `now`, up to the
 * next whole minute (the picker works in minutes, so its earliest choice must
 * itself pass the check). */
function earliestFrom(now: number, retentionDays: number): Date {
  return new Date(Math.ceil((now - retentionDays * 86400 * 1000) / 60_000) * 60_000);
}

/** A `datetime-local` value ("2026-12-05T09:30") for a Date, in local time. */
function localInput(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

/** What's resyncing: a feed's sources, all of them (no `ids`) or some, and
 * how to name them ("r/selfhosted", "3 sources", "all 40 sources"). */
export type SeekTarget = { feedId: string; ids?: string[]; display: string };

/** What a resync does, in words: "2 collect posts again | 1 skips ahead". */
function tally(result: SourceSeekResult): string {
  const parts = [];
  if (result.rewound) parts.push(`${formatCount(result.rewound)} ${result.rewound === 1 ? "collects" : "collect"} posts again`);
  if (result.advanced) parts.push(`${formatCount(result.advanced)} ${result.advanced === 1 ? "skips" : "skip"} ahead`);
  if (result.unchanged) parts.push(`${formatCount(result.unchanged)} already there`);
  return parts.join(" | ") || "Nothing changes";
}

/** Resync sources from a time: the next poll collects posts from then on.
 * Going back collects posts again (ones already collected aren't
 * duplicated); going forward skips what was posted in between. Preview what
 * changes, then resync. */
export function SeekDrawer({
  target,
  retentionDays,
  open,
  onClose,
  afterLeave,
}: {
  target: SeekTarget;
  /** How long the feed keeps items: the furthest back a resync can go. */
  retentionDays: number;
  open: boolean;
  onClose: () => void;
  afterLeave: () => void;
}) {
  const id = useId();
  const notify = useNotification();
  const [to, setTo] = useState<SeekTo>(SEEK_TO.TODAY);
  const [ago, setAgo] = useState<PollInterval>({ amount: "24", unit: POLL_UNIT.HOURS });
  const agoSeconds = secondsOf(ago);
  // The clock as the drawer opened: the bounds a chosen time is checked against.
  const [openedAt] = useState(() => Date.now());
  const earliest = earliestFrom(openedAt, retentionDays);
  // Yesterday's midnight, unless the feed keeps less than that.
  const [at, setAt] = useState(() =>
    localInput(new Date(Math.max(startOfDay(1).getTime(), earliestFrom(openedAt, retentionDays).getTime()))),
  );
  const [preview, setPreview] = useState<SourceSeekResult | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  /** The choice changed: what was previewed, or refused, was about the old one. */
  function changed() {
    setPreview(null);
    setError("");
  }

  const atDate = new Date(at);
  const value =
    to === SEEK_TO.AGO
      ? agoSeconds === null
        ? ""
        : `${Math.max(1, Math.round(agoSeconds / 60))}m`
      : to === SEEK_TO.AT
        ? Number.isNaN(atDate.getTime())
          ? ""
          : atDate.toISOString()
        : to === SEEK_TO.TODAY
          ? startOfDay(0).toISOString()
          : to === SEEK_TO.YESTERDAY
            ? startOfDay(1).toISOString()
            : to === SEEK_TO.THIS_WEEK
              ? startOfWeek().toISOString()
              : to;
  const atProblem =
    to !== SEEK_TO.AT
      ? ""
      : !value
        ? "Choose a date and time."
        : atDate.getTime() > openedAt
          ? "Choose a time that has passed."
          : atDate < earliest
            ? `Up to ${daysOf(retentionDays)} back: this feed keeps items for ${daysOf(retentionDays)}.`
            : "";
  const agoProblem =
    to !== SEEK_TO.AGO
      ? ""
      : agoSeconds === null
        ? "Enter how long ago, above zero."
        : agoSeconds > retentionDays * 86400
          ? `Up to ${daysOf(retentionDays)} back: this feed keeps items for ${daysOf(retentionDays)}.`
          : "";
  const problem = agoProblem || atProblem;
  // Only the presets the feed's retention reaches.
  const options = Object.values(SEEK_TO)
    .filter((option) => (REACH_DAYS[option] ?? 0) <= retentionDays)
    .map((option) => ({
      value: option,
      label: option === SEEK_TO.OLDEST ? `${SEEK_LABEL[option]} (${daysOf(retentionDays)})` : SEEK_LABEL[option],
    }));

  async function run(dryRun: boolean) {
    setBusy(true);
    setError("");
    // One request for every source in the target, previewed or applied as one.
    const res = await feedActions.seekFeed(target.feedId, value, { dryRun, ids: target.ids });
    setBusy(false);
    if (redirectIfUnauthenticated(res)) return;
    if (res.status !== RESULT.OK) {
      setPreview(null);
      // A refused time is keyed under `to` (e.g. older than the feed keeps items).
      setError(fieldErrors(res.body).to ?? res.message);
      return;
    }
    if (dryRun) {
      setPreview(res.data);
      return;
    }
    notify({ title: "Resyncing", body: tally(res.data) });
    onClose();
  }

  const subject = target.display;
  return (
    <Drawer
      open={open}
      onClose={busy ? () => {} : onClose}
      afterLeave={afterLeave}
      width="md"
      title="Resync from…"
      description={`For ${subject}`}
      footer={
        <FormActions>
          <Button variant="outline" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          {preview ? (
            <Button loading={busy} onClick={() => void run(false)}>
              {busy ? "Resyncing…" : "Resync"}
            </Button>
          ) : (
            <Button loading={busy} disabled={Boolean(problem)} onClick={() => void run(true)}>
              {busy ? "Checking…" : "Preview"}
            </Button>
          )}
        </FormActions>
      }
    >
      <div className="space-y-4">
        <FormField label="Resync from" htmlFor={`${id}-to`}>
          <Select
            id={`${id}-to`}
            label="Resync from"
            value={to}
            onChange={(next) => {
              setTo(next);
              changed();
            }}
            options={options}
          />
        </FormField>
        {to === SEEK_TO.AGO && (
          <FormField label="How long ago" htmlFor={`${id}-ago`} error={agoProblem}>
            <div className="flex gap-2">
              <Input
                id={`${id}-ago`}
                type="number"
                inputMode="decimal"
                min={0}
                step="any"
                value={ago.amount}
                invalid={Boolean(agoProblem)}
                className="min-w-0 flex-1"
                onChange={(event) => {
                  setAgo({ ...ago, amount: event.target.value });
                  changed();
                }}
              />
              <Select
                label="Unit"
                className="w-36"
                value={ago.unit}
                onChange={(unit) => {
                  setAgo({ ...ago, unit });
                  changed();
                }}
                options={Object.values(POLL_UNIT).map((unit) => ({ value: unit, label: AGO_UNIT_LABEL[unit] }))}
              />
            </div>
          </FormField>
        )}
        {to === SEEK_TO.AT && (
          <FormField label="From" htmlFor={`${id}-at`} error={atProblem}>
            <Input
              id={`${id}-at`}
              type="datetime-local"
              value={at}
              min={localInput(earliest)}
              max={localInput(new Date(openedAt))}
              invalid={Boolean(atProblem)}
              onChange={(event) => {
                setAt(event.target.value);
                changed();
              }}
            />
          </FormField>
        )}
        <p className="text-sm text-muted">
          The next poll collects posts from this time on. Going back collects posts again; ones already collected
          aren&apos;t duplicated. Going forward skips what was posted in between.
        </p>
        {preview && (
          <p className="text-sm text-foreground" aria-live="polite">
            From <LocalTime iso={preview.to} format={TIME_FORMAT.MINUTE} />: {tally(preview)}.
          </p>
        )}
        {error && (
          <p role="alert" className="text-sm text-danger">
            {error}
          </p>
        )}
      </div>
    </Drawer>
  );
}
