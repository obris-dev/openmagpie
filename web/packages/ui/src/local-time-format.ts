// How a moment reads: the pure half of LocalTime and RelativeTime, so the
// formats are testable in any zone and at any "now" a test names.

/** The ways the app shows a moment: the day it happened (DATE with its
 * year), the day and the minute, a STAMP (the minute with its year, for a
 * moment that can fall in any year), a MOMENT (the minute, with the year only
 * when it isn't this one, decided in the zone it's shown in), or the CLOCK
 * (the time of day alone). */
export const TIME_FORMAT = {
  DAY: "day",
  DATE: "date",
  MINUTE: "minute",
  STAMP: "stamp",
  MOMENT: "moment",
  CLOCK: "clock",
} as const;
export type TimeFormat = (typeof TIME_FORMAT)[keyof typeof TIME_FORMAT];

type FixedFormat = Exclude<TimeFormat, typeof TIME_FORMAT.MOMENT>;

const OPTIONS: Record<FixedFormat, Intl.DateTimeFormatOptions> = {
  [TIME_FORMAT.DAY]: { month: "short", day: "numeric" },
  [TIME_FORMAT.DATE]: { year: "numeric", month: "short", day: "numeric" },
  [TIME_FORMAT.MINUTE]: { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" },
  [TIME_FORMAT.STAMP]: { year: "numeric", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" },
  [TIME_FORMAT.CLOCK]: { hour: "numeric", minute: "2-digit" },
};

/** The year a moment falls in, in `timeZone` (the reader's own when undefined). */
function yearIn(at: Date, timeZone?: string): string {
  return at.toLocaleString("en-US", { year: "numeric", timeZone });
}

/** The moment in `timeZone` (the reader's own when undefined), or "" for
 * a value that is not a time. A time of day names its zone only when
 * it is not the reader's, since a bare time reads as local. */
export function formatMoment(iso: string, format: TimeFormat, timeZone?: string, now: Date = new Date()): string {
  const at = new Date(iso);
  if (Number.isNaN(at.getTime())) return "";
  const fixed =
    format === TIME_FORMAT.MOMENT
      ? yearIn(at, timeZone) === yearIn(now, timeZone)
        ? TIME_FORMAT.MINUTE
        : TIME_FORMAT.STAMP
      : format;
  const options = OPTIONS[fixed];
  const named = timeZone !== undefined && options.hour !== undefined;
  return at.toLocaleString("en-US", { ...options, timeZone, timeZoneName: named ? "short" : undefined });
}

const MINUTE_MS = 60_000;
const HOUR_MS = 60 * MINUTE_MS;
const DAY_MS = 24 * HOUR_MS;
// Past this, "41d ago" reads worse than the date itself.
const RELATIVE_LIMIT_MS = 30 * DAY_MS;

/** How long ago (or until) `iso` is from `now`, compactly: "just now",
 * "3m ago", "5h ago", "2d ago", "in 4m". Older than a month (or further
 * ahead) falls back to the day, in the reader's zone. "" for a non-time. */
export function formatRelative(iso: string, now: number): string {
  const at = new Date(iso).getTime();
  if (Number.isNaN(at)) return "";
  const delta = now - at;
  const span = Math.abs(delta);
  if (span < MINUTE_MS) return "just now";
  if (span >= RELATIVE_LIMIT_MS) return formatMoment(iso, TIME_FORMAT.DAY);
  const amount =
    span < HOUR_MS ? `${Math.floor(span / MINUTE_MS)}m` : span < DAY_MS ? `${Math.floor(span / HOUR_MS)}h` : `${Math.floor(span / DAY_MS)}d`;
  return delta >= 0 ? `${amount} ago` : `in ${amount}`;
}
