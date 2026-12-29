/** A URL as `UrlInput` holds it: its scheme, picked from a short list (so
 * nobody types one), and the rest, typed or pasted. */

export const URL_SCHEME = { HTTPS: "https://", HTTP: "http://" } as const;
export type UrlScheme = (typeof URL_SCHEME)[keyof typeof URL_SCHEME];

/** The schemes offered, the default first. */
export const URL_SCHEMES: readonly UrlScheme[] = [URL_SCHEME.HTTPS, URL_SCHEME.HTTP];

/** The scheme `text` starts with (in any case), or null. */
export function schemeOf(text: string): UrlScheme | null {
  const lower = text.trimStart().toLowerCase();
  return URL_SCHEMES.find((scheme) => lower.startsWith(scheme)) ?? null;
}

/** `url` split into its scheme and the rest: a pasted or saved scheme moves
 * into the scheme (`fallback` when it names none), the rest is what follows. */
export function splitUrl(url: string, fallback: UrlScheme = URL_SCHEME.HTTPS): { scheme: UrlScheme; rest: string } {
  const scheme = schemeOf(url);
  return scheme ? { scheme, rest: url.trimStart().slice(scheme.length) } : { scheme: fallback, rest: url };
}

/** The parts of the rest of a URL (after its scheme): its host, lowercased,
 * without a sign-in or a trailing dot ("" when none, or an IPv6 one left
 * open); its port ("" when none); its path, without a query or a fragment. */
export function urlPartsOf(rest: string): { host: string; port: string; path: string } {
  const trimmed = rest.trim();
  const end = trimmed.search(/[/?#]/);
  const authority = (end < 0 ? trimmed : trimmed.slice(0, end)).replace(/^.*@/, "");
  const path = end < 0 ? "" : (trimmed.slice(end).split(/[?#]/)[0] ?? "");
  const bracket = authority.startsWith("[") ? authority.indexOf("]") : -1;
  if (authority.startsWith("[") && bracket < 0) return { host: "", port: "", path };
  const host = bracket >= 0 ? authority.slice(0, bracket + 1) : (authority.split(":")[0] ?? "");
  const afterHost = authority.slice(host.length);
  const port = afterHost.startsWith(":") ? afterHost.slice(1) : "";
  return { host: host.toLowerCase().replace(/\.$/, ""), port, path };
}

/** The URL from its scheme and the rest; "" while the rest is empty, so an
 * untouched box reads as empty, not as a bare scheme. */
export function joinUrl(scheme: UrlScheme, rest: string): string {
  return rest.trim() ? `${scheme}${rest.trim()}` : "";
}
