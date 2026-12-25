// A short time ago, picked as an amount and minutes or hours, from a minute
// up to a day: a new source's first poll and a watch started with earlier
// posts. A feature sends its own value from it (a time, a duration).

import { AGO_UNIT_LABEL, INTERVAL_UNIT, INTERVAL_UNIT_SECONDS, secondsOf } from "./interval";

export const DAY_HOURS = 24;

export const AGO_UNITS = [INTERVAL_UNIT.MINUTES, INTERVAL_UNIT.HOURS] as const;
export type AgoUnit = (typeof AGO_UNITS)[number];
/** The unit choices, worded as a time ago ("hours ago"). */
export const AGO_UNIT_OPTIONS = AGO_UNITS.map((unit) => ({ value: unit, label: AGO_UNIT_LABEL[unit] }));

export type AgoAmount = { amount: string; unit: AgoUnit };
export const AGO_DEFAULT: AgoAmount = { amount: "2", unit: INTERVAL_UNIT.HOURS };

/** Why the amount can't be sent, or "" when it can. `overMax` replaces
 * "Choose up to N hours." where the limit has its own reason. */
export function agoProblem(amount: AgoAmount, maxHours: number, overMax?: string): string {
  const seconds = secondsOf(amount);
  if (seconds === null || seconds < INTERVAL_UNIT_SECONDS[INTERVAL_UNIT.MINUTES]) return "Enter at least 1 minute.";
  if (seconds > maxHours * INTERVAL_UNIT_SECONDS[INTERVAL_UNIT.HOURS]) return overMax ?? `Choose up to ${maxHours} hours.`;
  return "";
}

/** The amount in whole minutes. Assumes no problem. */
export function agoMinutes(amount: AgoAmount): number {
  return Math.round((secondsOf(amount) ?? 0) / INTERVAL_UNIT_SECONDS[INTERVAL_UNIT.MINUTES]);
}
