/** A saved secret as the server sends it back, for any kind that has one (a
 * webhook's URL path and header values, an OpenBower step's URL): masked,
 * and taken back as "keep the saved one" (the server's `REDACTED`,
 * `merge_preserving`). */

/** What a saved secret comes back as. */
export const MASKED = "***";

/** Whether `url` is the masked form of a saved one: `scheme://host/***`, or
 * the bare sentinel for a stored URL the server couldn't read (its
 * `looks_redacted_url`). */
export function isMaskedUrl(url: string): boolean {
  return url === MASKED || url.endsWith(`/${MASKED}`);
}
