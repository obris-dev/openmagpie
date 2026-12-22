import type { RangeView } from "@magpie/api-utils";
import { TIME_FORMAT, formatMoment, type DateRange } from "@magpie/ui";

import { atClock, isMidnight, localClock as clockInput, startOfDay, startOfWeek } from "@/app/_lib/local-time";

/** The time range a page's counts and runs cover (a watch's, a step's,
 * Activity's), as the URL holds it: `since` / `until`, each a relative duration (`7d`, `36h`) or an exact
 * ISO time, the grammar the server's summary and run list share. Neither is
 * the default, the last 7 days. Calendar ranges (today, a picked day) are
 * worked out in the reader's own time zone and sent as exact times. */
export type RangeQuery = RangeView;

/** A range as the server resolved it (a summary's `since` and `until`): what
 * a page's counts cover, and what its runs, its chart and the next page are
 * read with. `until` is the moment the counts were taken to for a range to
 * now, and null only from a server that doesn't echo it. */
export type RunRange = { since: string; until?: string | null };

/** A server page's `searchParams` (where a param can repeat) as a reader for
 * `rangeOf`: a repeated value reads as the first, as the browser's
 * `URLSearchParams.get` does, so the page and its picker agree. */
export function searchReader(params: Record<string, string | string[] | undefined>): {
  get: (name: string) => string | null;
} {
  return {
    get: (name) => {
      const value = params[name];
      return (Array.isArray(value) ? value[0] : value) ?? null;
    },
  };
}

export const RANGE_PRESET = {
  TODAY: "today",
  YESTERDAY: "yesterday",
  THIS_WEEK: "this-week",
  LAST_24_HOURS: "24h",
  LAST_7_DAYS: "7d",
  LAST_30_DAYS: "30d",
} as const;
export type RangePreset = (typeof RANGE_PRESET)[keyof typeof RANGE_PRESET];

/** How each preset ends a sentence ("No runs passed today"). */
const PRESET_PHRASE: Record<RangePreset, string> = {
  [RANGE_PRESET.TODAY]: "today",
  [RANGE_PRESET.YESTERDAY]: "yesterday",
  [RANGE_PRESET.THIS_WEEK]: "this week",
  [RANGE_PRESET.LAST_24_HOURS]: "in the last 24 hours",
  [RANGE_PRESET.LAST_7_DAYS]: "in the last 7 days",
  [RANGE_PRESET.LAST_30_DAYS]: "in the last 30 days",
};

const PRESET_LABEL: Record<RangePreset, string> = {
  [RANGE_PRESET.TODAY]: "Today",
  [RANGE_PRESET.YESTERDAY]: "Yesterday",
  [RANGE_PRESET.THIS_WEEK]: "This week",
  [RANGE_PRESET.LAST_24_HOURS]: "Last 24 hours",
  [RANGE_PRESET.LAST_7_DAYS]: "Last 7 days",
  [RANGE_PRESET.LAST_30_DAYS]: "Last 30 days",
};

/** The presets in the order the picker lists them. */
export const RANGE_PRESETS: RangePreset[] = Object.values(RANGE_PRESET);

/** The units a "Last N" range is typed in, and their letter in the URL. */
export const AGO_UNIT = { MINUTES: "m", HOURS: "h", DAYS: "d" } as const;
export type AgoUnit = (typeof AGO_UNIT)[keyof typeof AGO_UNIT];
const AGO_WORD: Record<AgoUnit, [string, string]> = {
  [AGO_UNIT.MINUTES]: ["minute", "minutes"],
  [AGO_UNIT.HOURS]: ["hour", "hours"],
  [AGO_UNIT.DAYS]: ["day", "days"],
};
const AGO = /^(\d+)([mhd])$/;

export function presetLabel(preset: RangePreset): string {
  return PRESET_LABEL[preset];
}

/** The unit's plural word ("hours"), for the picker's unit menu. */
export function agoUnitWord(unit: AgoUnit): string {
  return AGO_WORD[unit][1];
}

/** A preset's query at `now`: the last 7 days is the default (no params). */
export function presetQuery(preset: RangePreset, now: Date = new Date()): RangeQuery {
  switch (preset) {
    case RANGE_PRESET.LAST_7_DAYS:
      return {};
    case RANGE_PRESET.LAST_24_HOURS:
    case RANGE_PRESET.LAST_30_DAYS:
      return { since: preset };
    case RANGE_PRESET.TODAY:
      return { since: startOfDay(0, now).toISOString() };
    case RANGE_PRESET.YESTERDAY:
      return { since: startOfDay(1, now).toISOString(), until: startOfDay(0, now).toISOString() };
    case RANGE_PRESET.THIS_WEEK:
      return { since: startOfWeek(now).toISOString() };
  }
}

/** "Last N minutes / hours / days". */
export function agoQuery(amount: number, unit: AgoUnit): RangeQuery {
  return { since: `${amount}${unit}` };
}

/** From `start`, up to `end` or now. */
export function datesQuery(start: Date, end: Date | null): RangeQuery {
  return end ? { since: start.toISOString(), until: end.toISOString() } : { since: start.toISOString() };
}

/** The URL params a range lives in. */
export const RANGE_PARAM = { SINCE: "since", UNTIL: "until" } as const;

/** The range a URL's query asks for. */
export function rangeOf(params: { get: (name: string) => string | null }, now: Date = new Date()): RangeQuery {
  const since = params.get(RANGE_PARAM.SINCE) || undefined;
  const until = params.get(RANGE_PARAM.UNTIL) || undefined;
  const query = { ...(since ? { since } : {}), ...(until ? { until } : {}) };
  // Only a range the picker could have made; anything else (a hand-edited or
  // stale link) reads as the default, so a page never asks the server for
  // what it would refuse, nor labels a range with a raw value.
  return isPickable(query, now) ? query : {};
}

/** How far back a range can reach, in the reader's calendar days (today is
 * the first): the calendar's earliest day. The server refuses an older start,
 * with slack for a day's start a little more than 365 times 24 hours back
 * (late in the day, or across a daylight saving change). */
export const MAX_RANGE_DAYS = 365;
const DAY_MS = 86_400_000;
/** The furthest back a start reads as within reach: one day more than the
 * reach, so the earliest calendar day's start (in any zone, the reader's or
 * the server page's) always is. Still inside the server's slack. */
const REACH_MS = (MAX_RANGE_DAYS + 1) * DAY_MS;
const UNIT_MS: Record<AgoUnit, number> = { m: 60_000, h: 3_600_000, d: DAY_MS };
const ISO = /^\d{4}-\d{2}-\d{2}T/;

function isPickable(query: RangeQuery, now: Date): boolean {
  if (!query.since) return !query.until; // the default; a lone `until` isn't one
  const ago = AGO.exec(query.since);
  if (ago) return !query.until && agoFits(Number(ago[1]), ago[2] as AgoUnit);
  if (!ISO.test(query.since) || (query.until && !ISO.test(query.until))) return false;
  const start = new Date(query.since).getTime();
  const end = query.until ? new Date(query.until).getTime() : now.getTime();
  return start <= now.getTime() && now.getTime() - start <= REACH_MS && start < end;
}

/** A Last N range within reach: a whole number, at most MAX_RANGE_DAYS back. */
function agoFits(amount: number, unit: AgoUnit): boolean {
  return Number.isInteger(amount) && amount >= 1 && amount * UNIT_MS[unit] <= MAX_RANGE_DAYS * DAY_MS;
}

/** A page's query (`search`, without its "?") with its range replaced by
 * `next` and the `clears` params dropped: "?outcome=gated&since=36h", or ""
 * when nothing is left. */
export function withRange(search: string, next: RangeQuery, clears: readonly string[] = []): string {
  const params = new URLSearchParams(search);
  for (const name of [...Object.values(RANGE_PARAM), ...clears]) params.delete(name);
  if (next.since) params.set(RANGE_PARAM.SINCE, next.since);
  if (next.until) params.set(RANGE_PARAM.UNTIL, next.until);
  const text = params.toString();
  return text ? `?${text}` : "";
}

/** One string per range, for keying what's read for it. */
export function rangeKey(query: { since?: string; until?: string | null }): string {
  return `${query.since ?? ""}|${query.until ?? ""}`;
}

/** The preset a query is, at `now` (a calendar preset matches while its day
 * or week lasts), else null. */
export function presetOf(query: RangeQuery, now: Date = new Date()): RangePreset | null {
  return RANGE_PRESETS.find((preset) => sameInstants(presetQuery(preset, now), query)) ?? null;
}

/** A "Last N" query's amount and unit, else null. */
export function agoOf(query: RangeQuery): { amount: number; unit: AgoUnit } | null {
  const match = query.until ? null : AGO.exec(query.since ?? "");
  return match ? { amount: Number(match[1]), unit: match[2] as AgoUnit } : null;
}

/** An exact range's bounds (`until` null: up to now), else null. */
export function datesOf(query: RangeQuery): { start: Date; end: Date | null } | null {
  if (!query.since || AGO.test(query.since)) return null;
  const start = new Date(query.since);
  const end = query.until ? new Date(query.until) : null;
  if (Number.isNaN(start.getTime()) || (end && Number.isNaN(end.getTime()))) return null;
  return { start, end };
}

/** How a range reads: `label` on the picker's button ("Last 7 days", "Dec 1
 * to 7"), `phrase` at the end of a sentence ("in the last 7 days", "from Dec
 * 1 to 7"), and `exact` under the page's title when the label leaves detail
 * out (a time of day), else null. */
export type RangeText = { label: string; phrase: string; exact: string | null };

export function describeRange(query: RangeQuery, now: Date = new Date()): RangeText {
  const preset = presetOf(query, now);
  if (preset) return { label: PRESET_LABEL[preset], phrase: PRESET_PHRASE[preset], exact: null };
  const ago = agoOf(query);
  if (ago) {
    const last = `last ${ago.amount} ${AGO_WORD[ago.unit][ago.amount === 1 ? 0 : 1]}`;
    return { label: `L${last.slice(1)}`, phrase: `in the ${last}`, exact: null };
  }
  const dates = datesOf(query);
  if (!dates) return { label: query.since ?? "", phrase: "in this range", exact: null };
  const { start, end } = dates;
  // Whole days (midnight to midnight) say all there is in their dates; an
  // end at midnight is the day before's end.
  const wholeDays = isMidnight(start) && (!end || isMidnight(end));
  const years = end ? [start, end] : [start, now];
  const withYear = years.some((date) => date.getFullYear() !== now.getFullYear());
  // One day's hours name the day once: "Dec 7, 9:00 AM to 5:30 PM".
  const endText = end && end.toDateString() === start.toDateString() ? clock(end) : end && moment(end, withYear);
  const exact = wholeDays ? null : end ? `${moment(start, withYear)} to ${endText}` : `Since ${moment(start, withYear)}`;
  if (!end) return { label: `Since ${day(start, withYear)}`, phrase: `since ${day(start, withYear)}`, exact };
  // An end at midnight closes the day before, whatever time the start has
  // (a day picked with a start time and no end time runs to its midnight).
  const label = span(start, isMidnight(end) ? new Date(end.getTime() - 1) : end, withYear);
  return { label, phrase: label.includes(" to ") ? `from ${label}` : `on ${label}`, exact };
}

function sameInstants(a: RangeQuery, b: RangeQuery): boolean {
  const at = (value?: string) => (value === undefined ? "" : AGO.test(value) ? value : String(new Date(value).getTime()));
  return at(a.since) === at(b.since) && at(a.until) === at(b.until);
}

// Formatted by the app's one time formatter, in the reader's own zone.

/** "Dec 1", or "Dec 1, 2025" with the year. */
function day(date: Date, withYear: boolean): string {
  return formatMoment(date.toISOString(), withYear ? TIME_FORMAT.DATE : TIME_FORMAT.DAY);
}

/** "10:00 AM". */
function clock(date: Date): string {
  return formatMoment(date.toISOString(), TIME_FORMAT.CLOCK);
}

/** "Dec 1, 10:00 AM", or "Dec 1, 2025, 10:00 AM" with the year. */
function moment(date: Date, withYear: boolean): string {
  return formatMoment(date.toISOString(), withYear ? TIME_FORMAT.STAMP : TIME_FORMAT.MINUTE);
}

/** "Dec 1" (one day), "Dec 1 to 7" (one month), "Nov 28 to Dec 7". */
function span(start: Date, last: Date, withYear: boolean): string {
  const sameDay = start.toDateString() === last.toDateString();
  if (sameDay) return day(start, withYear);
  const sameMonth = start.getFullYear() === last.getFullYear() && start.getMonth() === last.getMonth();
  if (sameMonth && !withYear) return `${day(start, false)} to ${last.getDate()}`;
  return `${day(start, withYear)} to ${day(last, withYear)}`;
}

/** What's being picked before Apply: a "Last N" range or days on the
 * calendar. */
export const DRAFT = { AGO: "ago", DATES: "dates" } as const;
export type Draft = (typeof DRAFT)[keyof typeof DRAFT];

/** The range a draft picks, or why it can't be applied yet. A day range runs
 * from its first day's start (or start time) to the end of its last day (or
 * its end time). */
export function pickedRange(
  draft: Draft | null,
  fields: DraftFields,
  now: Date,
): { query: RangeQuery | null; problem: string | null } {
  if (draft === DRAFT.AGO) {
    const amount = Number(fields.amount);
    if (!Number.isInteger(amount) || amount < 1) return { query: null, problem: "Enter how many, a whole number above zero." };
    if (!agoFits(amount, fields.unit)) return { query: null, problem: `Up to ${MAX_RANGE_DAYS} days back.` };
    return { query: agoQuery(amount, fields.unit), problem: null };
  }
  if (draft === DRAFT.DATES) {
    const from = fields.days?.from;
    if (!from) return { query: null, problem: "Pick a day, or a first and last day." };
    const to = fields.days?.to ?? from;
    const start = atClock(from, fields.startTime);
    const end = fields.endTime ? atClock(to, fields.endTime) : startOfDay(-1, to);
    if (end <= start) return { query: null, problem: "The end must come after the start." };
    if (start > now) return { query: null, problem: "The start can't be later than now." };
    // A day range reaching past now (no end time typed) runs up to now; an
    // end time someone typed is kept, so a link to it means the same tomorrow.
    const query = datesQuery(start, end > now && !fields.endTime ? null : end);
    // Only what the URL reads back as itself (`rangeOf`), never a range
    // applied and then silently read as the default.
    if (!isPickable(query, now)) return { query: null, problem: `Up to ${MAX_RANGE_DAYS} days back.` };
    return { query, problem: null };
  }
  return { query: null, problem: null };
}

/** The picker's fields, as typed: a Last N amount and unit, days on the
 * calendar, and optional times ("" for none). */
export type DraftFields = { amount: string; unit: AgoUnit; days: DateRange | undefined; startTime: string; endTime: string };

/** The picker's fields for a range it shows (the reverse of `pickedRange`):
 * a preset leaves them at their defaults with nothing picked; a Last N fills
 * its row; exact bounds fill the calendar, the day before a midnight end
 * being the last day, and the times only where they aren't midnight. */
export function draftOf(query: RangeQuery, now: Date): { draft: Draft | null; fields: DraftFields } {
  const fields: DraftFields = { amount: "36", unit: AGO_UNIT.HOURS, days: undefined, startTime: "", endTime: "" };
  if (presetOf(query, now)) return { draft: null, fields };
  const ago = agoOf(query);
  if (ago) return { draft: DRAFT.AGO, fields: { ...fields, amount: String(ago.amount), unit: ago.unit } };
  const dates = datesOf(query);
  if (!dates) return { draft: null, fields };
  const { start, end } = dates;
  const last = !end ? now : isMidnight(end) ? new Date(end.getTime() - 1) : end;
  return {
    draft: DRAFT.DATES,
    fields: {
      ...fields,
      days: { from: start, to: last < start ? start : last },
      startTime: isMidnight(start) ? "" : clockInput(start),
      endTime: end && !isMidnight(end) ? clockInput(end) : "",
    },
  };
}

