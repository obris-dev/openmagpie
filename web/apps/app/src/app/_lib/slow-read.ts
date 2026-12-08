/** How long a read may take before its loading state shows (DESIGN.md,
 * "Loading"): a read that lands sooner goes straight to its answer, so a
 * fast one never flashes a skeleton or a dimmed list. */
export const SLOW_READ_MS = 200;
