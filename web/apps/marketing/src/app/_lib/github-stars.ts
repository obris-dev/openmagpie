import { links } from "./constants";

// Bounds the build when GitHub is slow; on any failure the nav shows no count.
const STARS_TIMEOUT_MS = 5_000;

/** The repo's star count, fetched when the page is built (it is static, so the
 * number is as fresh as the last deploy and no visitor ever calls GitHub).
 * Null when GitHub can't be reached or answers off shape. */
export async function getStarCount(): Promise<number | null> {
  const repo = new URL(links.github).pathname.replace(/^\/|\/$/g, "");
  try {
    const res = await fetch(`https://api.github.com/repos/${repo}`, {
      headers: { Accept: "application/vnd.github+json", "User-Agent": "openmagpie-marketing-build" },
      cache: "force-cache",
      signal: AbortSignal.timeout(STARS_TIMEOUT_MS),
    });
    if (!res.ok) return null;
    const body: unknown = await res.json();
    const count = (body as { stargazers_count?: unknown }).stargazers_count;
    return typeof count === "number" && Number.isFinite(count) ? count : null;
  } catch {
    return null;
  }
}

/** 118 -> "118", 1234 -> "1.2k", 12000 -> "12k": the compact form other
 * open-source sites use next to the GitHub mark. */
export function formatStarCount(count: number): string {
  if (count < 1000) return String(count);
  return `${(count / 1000).toFixed(1).replace(/\.0$/, "")}k`;
}
