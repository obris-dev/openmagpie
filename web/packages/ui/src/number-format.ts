// How a count reads ("1,093"). Pinned to one locale like the time formats: a
// count rendered on the server (Node's default locale) and again in the browser
// (the reader's) must come out the same, or hydration fails ("1,093" vs "1.093").
const COUNT = new Intl.NumberFormat("en-US");

/** A count with thousands separators, the same on the server and the client. */
export function formatCount(n: number): string {
  return COUNT.format(n);
}

// Where a count starts reading compact ("12K"): below it every digit shows,
// since people compare these numbers against the list behind them.
const COMPACT_FROM = 10_000;
const COMPACT = new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 1 });

/** A count that stays short as it grows: every digit up to 9,999 ("4,821"),
 * then compact ("12K", "1.2M"). Pinned to one locale like `formatCount`. Show
 * the exact number beside it (`CompactCount` does). */
export function formatCompactCount(n: number): string {
  return Math.abs(n) < COMPACT_FROM ? COUNT.format(n) : COMPACT.format(n);
}
