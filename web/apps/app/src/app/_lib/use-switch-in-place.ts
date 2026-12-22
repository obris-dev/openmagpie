import { useEffect, useRef, type MouseEvent } from "react";

import { isPlainClick } from "./plain-click";

/** Get a view with this `href` ready (its first page read); `signal` aborts
 * when the switch is dropped. */
export type PrepareSwitch = (href: string, signal: AbortSignal) => Promise<void>;

/** Switching between views that differ only by query, in place (a step's
 * outcome tabs, Activity's figures): a plain click on one of their links
 * doesn't navigate; the page gets that view ready (`prepare`), then the URL
 * changes (`history.pushState`, which the router syncs with
 * `useSearchParams`), so whatever reads the query renders the new view all
 * at once, with no server render and no jump. A switch still waiting is
 * dropped when you move on: a later click aborts it (and its read), so does
 * leaving the page, and if the URL changed meanwhile (a run opened, Back)
 * the switch is skipped. The link to the view already shown (`current`)
 * adds no history entry, its URL replacing the current one's (it still drops
 * a switch waiting). The links stay real: a new-tab click (a modifier
 * key) opens one, and Back, Forward and a copied link work as for any URL.
 * Without `prepare`, a click navigates as any link does. Returns the click
 * handler for each link, given its `href`. */
export function useSwitchInPlace(prepare?: PrepareSwitch) {
  const pending = useRef<AbortController | null>(null);
  useEffect(() => () => pending.current?.abort(), []);
  return async (event: MouseEvent<HTMLAnchorElement>, href: string, current = false) => {
    if (!prepare || !isPlainClick(event)) return;
    event.preventDefault();
    pending.current?.abort();
    const switching = new AbortController();
    pending.current = switching;
    const from = window.location.href;
    await prepare(href, switching.signal);
    if (switching.signal.aborted) return;
    pending.current = null;
    if (window.location.href !== from) return;
    if (current) window.history.replaceState(null, "", href);
    else window.history.pushState(null, "", href);
  };
}
