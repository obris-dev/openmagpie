"use client";

import { useSyncExternalStore } from "react";

const noSubscribe = () => () => {};

/** False on the server and in the first render that hydrates it, true after:
 * for what reads differently in the reader's own time zone, which the server
 * doesn't know (render the zone-free version until then, so both agree). */
export function useHydrated(): boolean {
  return useSyncExternalStore(
    noSubscribe,
    () => true,
    () => false,
  );
}
