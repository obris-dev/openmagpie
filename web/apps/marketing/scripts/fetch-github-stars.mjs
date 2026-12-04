// Prints the repo's current star count to stdout for the build, which passes it
// to Next as NEXT_PUBLIC_GITHUB_STARS (see the `build` script in package.json).
// The nav reads that, so rendering never calls GitHub: the marketing Worker
// renders per request, and a runtime fetch would hit GitHub's rate limit for
// every visitor.
//
// Transient failures are retried briefly. On any final failure (offline, rate
// limited, an unexpected response) it prints nothing and exits 0, so the build
// continues and the nav shows the plain "GitHub" label: the count is either
// live or absent, never stale. All messages go to stderr; stdout is only the
// number.
import { execSync } from "node:child_process";

const TIMEOUT_MS = 5_000;

// owner/repo from the checkout's own remote, so the repo name lives in one place.
function repoSlug() {
  const url = execSync("git remote get-url origin").toString().trim();
  const match = url.match(/github\.com[:/]([^/]+\/[^/]+?)(?:\.git)?$/);
  return match ? match[1] : null;
}

// Waits before each retry of a transient failure (network, timeout, 5xx). A rate
// limit is not retried: GitHub's quota resets on an hourly clock, not in seconds.
const RETRY_DELAYS_MS = [1_000, 3_000];

// A failure that retrying will not fix (rate limited, not found, an odd body).
class Permanent extends Error {}

const sleep = (ms) => new Promise((done) => setTimeout(done, ms));

// GITHUB_TOKEN (a build secret, never NEXT_PUBLIC_) lifts the shared-IP
// anonymous quota of 60 requests an hour to the token's own 5,000. It is only
// ever sent to api.github.com and never logged.
function headers(token) {
  const base = { Accept: "application/vnd.github+json", "User-Agent": "openmagpie-marketing-build" };
  return token ? { ...base, Authorization: `Bearer ${token}` } : base;
}

function rateLimitMessage(res) {
  const reset = Number(res.headers.get("x-ratelimit-reset"));
  const when = Number.isFinite(reset) && reset > 0 ? `, resets ${new Date(reset * 1000).toISOString()}` : "";
  return `rate limited (${res.status}${when})`;
}

async function fetchOnce(slug, token) {
  const res = await fetch(`https://api.github.com/repos/${slug}`, {
    headers: headers(token),
    signal: AbortSignal.timeout(TIMEOUT_MS),
  });
  if (res.ok) {
    const body = await res.json();
    if (typeof body.stargazers_count !== "number") throw new Permanent("no stargazers_count in the response");
    return body.stargazers_count;
  }
  const limited = res.status === 429 || (res.status === 403 && res.headers.get("x-ratelimit-remaining") === "0");
  if (limited) throw new Permanent(rateLimitMessage(res));
  if (res.status >= 500) throw new Error(`GitHub answered ${res.status}`);
  throw new Permanent(`GitHub answered ${res.status}`);
}

async function fetchStars(slug) {
  let token = process.env.GITHUB_TOKEN?.trim() || null;
  for (let attempt = 0; ; attempt++) {
    try {
      return { stars: await fetchOnce(slug, token), authenticated: token !== null };
    } catch (error) {
      // An expired or revoked token: carry on anonymously rather than fail.
      if (token && error instanceof Permanent && /answered 401/.test(error.message)) {
        console.error("github stars: GITHUB_TOKEN was rejected (401), trying without it");
        token = null;
        continue;
      }
      if (error instanceof Permanent || attempt >= RETRY_DELAYS_MS.length) throw error;
      await sleep(RETRY_DELAYS_MS[attempt]);
    }
  }
}

try {
  const slug = repoSlug();
  if (!slug) throw new Error("origin is not a GitHub remote");
  const { stars, authenticated } = await fetchStars(slug);
  console.error(`github stars: ${stars} (${authenticated ? "authenticated" : "anonymous"})`);
  process.stdout.write(String(stars));
} catch (error) {
  console.error(`github stars: none this build, the nav shows "GitHub" (${error.message})`);
}
