/** The repo's star count, fetched once per build by
 * scripts/fetch-github-stars.mjs and baked in as NEXT_PUBLIC_GITHUB_STARS.
 * Null when the build couldn't get it (and in `next dev`), so the nav shows the
 * plain "GitHub" label instead of a stale number. */
const raw = process.env.NEXT_PUBLIC_GITHUB_STARS;
export const STAR_COUNT: number | null = raw && /^\d+$/.test(raw) ? Number(raw) : null;

/** 118 -> "118", 1234 -> "1.2k", 12000 -> "12k": the compact form other
 * open-source sites use next to the GitHub mark. */
export function formatStarCount(count: number): string {
  if (count < 1000) return String(count);
  return `${(count / 1000).toFixed(1).replace(/\.0$/, "")}k`;
}
