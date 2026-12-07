// A poll interval as people type it: an amount and a unit ("45 minutes",
// "2 hours"), held as text while they type and sent as seconds.

export const POLL_UNIT = { MINUTES: "minutes", HOURS: "hours", DAYS: "days" } as const;
export type PollUnit = (typeof POLL_UNIT)[keyof typeof POLL_UNIT];

export const POLL_UNIT_SECONDS: Record<PollUnit, number> = {
  [POLL_UNIT.MINUTES]: 60,
  [POLL_UNIT.HOURS]: 3_600,
  [POLL_UNIT.DAYS]: 86_400,
};

// The server's floor is a minute; the ceiling keeps a typo (an extra zero)
// from setting a feed that effectively never polls.
export const POLL_MIN_SECONDS = 60;
export const POLL_MAX_SECONDS = 30 * 86_400;

export type PollInterval = { amount: string; unit: PollUnit };

/** Seconds as the largest unit that holds them whole ("2 hours", not "120
 * minutes"); anything not a whole number of minutes shows as fractional
 * minutes. */
export function pollIntervalOf(seconds: number): PollInterval {
  for (const unit of [POLL_UNIT.DAYS, POLL_UNIT.HOURS]) {
    if (seconds % POLL_UNIT_SECONDS[unit] === 0) return { amount: String(seconds / POLL_UNIT_SECONDS[unit]), unit };
  }
  return { amount: String(Math.round((seconds / 60) * 100) / 100), unit: POLL_UNIT.MINUTES };
}

/** The interval in whole seconds, or null when the amount isn't a number
 * above zero. */
export function secondsOf({ amount, unit }: PollInterval): number | null {
  const value = Number(amount.trim());
  if (!amount.trim() || !Number.isFinite(value) || value <= 0) return null;
  return Math.round(value * POLL_UNIT_SECONDS[unit]);
}

/** Why an interval can't be saved, or "" when it can. */
export function pollIntervalProblem(interval: PollInterval): string {
  const seconds = secondsOf(interval);
  if (seconds === null || seconds < POLL_MIN_SECONDS || seconds > POLL_MAX_SECONDS) {
    return "Choose between 1 minute and 30 days.";
  }
  return "";
}
