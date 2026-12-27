"use client";

import { useSyncExternalStore } from "react";

/** Tailwind's `sm` breakpoint, where a page header's shown actions become buttons. */
const WIDE = "(min-width: 40rem)";

function subscribe(onChange: () => void): () => void {
  const query = window.matchMedia(WIDE);
  query.addEventListener("change", onChange);
  return () => query.removeEventListener("change", onChange);
}

/** True from `sm` up. False on the server and while hydrating: read it only
 * for what renders after a click (a menu's items), never for markup the
 * server draws too. */
export function useWide(): boolean {
  return useSyncExternalStore(
    subscribe,
    () => window.matchMedia(WIDE).matches,
    () => false,
  );
}
