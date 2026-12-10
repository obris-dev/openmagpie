/** Time math in the reader's own time zone, shared by the resync drawer and a
 * watch's range picker, so both agree on when today or this week starts. The
 * server's day keywords mean UTC midnight, which isn't anyone's "today", so
 * day starts are worked out here and sent as exact times. */

/** Local midnight `daysBack` days before `now`. */
export function startOfDay(daysBack: number, now: Date = new Date()): Date {
  const day = new Date(now);
  day.setHours(0, 0, 0, 0);
  day.setDate(day.getDate() - daysBack);
  return day;
}

/** The first day of the reader's week (their locale's, else Monday), as Date
 * counts days (Sunday 0). */
export function weekStartDay(): number {
  try {
    const locale = new Intl.Locale(navigator.language) as Intl.Locale & { getWeekInfo?: () => { firstDay: number } };
    const firstDay = locale.getWeekInfo?.().firstDay;
    if (firstDay) return firstDay % 7; // Intl counts Monday 1 .. Sunday 7; Date counts Sunday 0.
  } catch {
    // An unknown locale falls back to Monday.
  }
  return 1;
}

/** Local midnight at the start of the reader's week. */
export function startOfWeek(now: Date = new Date(), firstDay: number = weekStartDay()): Date {
  const today = startOfDay(0, now);
  return startOfDay((today.getDay() - firstDay + 7) % 7, now);
}

/** A `datetime-local` value ("2026-12-05T09:30") for a Date, in local time. */
export function localInput(date: Date): string {
  return `${localDay(date)}T${localClock(date)}`;
}

/** A `time` input's value ("09:30") for a Date, in local time. */
export function localClock(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

/** A `date` value ("2026-12-05") for a Date, in local time. */
function localDay(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

/** `day` (any time on it) at the local `clock` time ("09:30"); midnight when
 * `clock` is empty or unreadable. */
export function atClock(day: Date, clock: string): Date {
  const [hours, minutes] = clock.split(":").map(Number);
  const at = new Date(day);
  at.setHours(Number.isFinite(hours) ? (hours ?? 0) : 0, Number.isFinite(minutes) ? (minutes ?? 0) : 0, 0, 0);
  return at;
}

/** Whether a Date is exactly local midnight. */
export function isMidnight(date: Date): boolean {
  return date.getHours() === 0 && date.getMinutes() === 0 && date.getSeconds() === 0 && date.getMilliseconds() === 0;
}
