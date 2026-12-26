/** A length of time as people say it: "5 min", "1 h", "2 d", "90 s". Used
 * for a feed's poll interval and a delivery step's digest window. */
export function formatInterval(seconds: number): string {
  if (seconds % 86_400 === 0) return `${seconds / 86_400} d`;
  if (seconds % 3600 === 0) return `${seconds / 3600} h`;
  if (seconds % 60 === 0) return `${seconds / 60} min`;
  return `${seconds} s`;
}

/** A length of time as people pick it: an amount (text, as typed) and a
 * unit ("45 | minutes", "2 | hours"), sent as seconds. A feed's poll interval
 * and a delivery step's digest window. */
export const INTERVAL_UNIT = { MINUTES: "minutes", HOURS: "hours", DAYS: "days" } as const;
export type IntervalUnit = (typeof INTERVAL_UNIT)[keyof typeof INTERVAL_UNIT];

/** A unit worded as a time ago ("hours ago"): a resync's, a new source's
 * first poll, a watch started with earlier posts. */
export const AGO_UNIT_LABEL: Record<IntervalUnit, string> = {
  [INTERVAL_UNIT.MINUTES]: "minutes ago",
  [INTERVAL_UNIT.HOURS]: "hours ago",
  [INTERVAL_UNIT.DAYS]: "days ago",
};

export const INTERVAL_UNIT_SECONDS: Record<IntervalUnit, number> = {
  [INTERVAL_UNIT.MINUTES]: 60,
  [INTERVAL_UNIT.HOURS]: 3_600,
  [INTERVAL_UNIT.DAYS]: 86_400,
};

export type IntervalAmount = { amount: string; unit: IntervalUnit };

/** Seconds as the largest unit that holds them whole ("2 hours", not "120
 * minutes"); anything not a whole number of minutes shows as fractional
 * minutes. */
export function intervalAmountOf(seconds: number): IntervalAmount {
  for (const unit of [INTERVAL_UNIT.DAYS, INTERVAL_UNIT.HOURS]) {
    if (seconds % INTERVAL_UNIT_SECONDS[unit] === 0) return { amount: String(seconds / INTERVAL_UNIT_SECONDS[unit]), unit };
  }
  return { amount: String(Math.round((seconds / 60) * 100) / 100), unit: INTERVAL_UNIT.MINUTES };
}

/** The interval in whole seconds, or null when the amount isn't a number
 * above zero. */
export function secondsOf({ amount, unit }: IntervalAmount): number | null {
  const value = Number(amount.trim());
  if (!amount.trim() || !Number.isFinite(value) || value <= 0) return null;
  return Math.round(value * INTERVAL_UNIT_SECONDS[unit]);
}

