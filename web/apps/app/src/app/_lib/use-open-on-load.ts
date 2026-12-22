"use client";

import { useEffect, useEffectEvent, useRef } from "react";
import { useRouter } from "next/navigation";

/** A page opened from a link that asks for something open at once (a list's
 * New drawer, `?new=1`; a watch's add-a-step, `?add=`; a Settings record,
 * `?edit=`): when `asked` (the ask is in the address), the address drops it
 * (back to `page`), so a reload or Back doesn't repeat it, and `open` runs,
 * once. `open` decides whether the page can act on it now (a watch already
 * live, an unknown value): one it can't is dropped all the same, never kept
 * to fire later. */
export function useOpenOnLoad(asked: boolean, open: () => void | Promise<void>, page: string): void {
  const router = useRouter();
  const opened = useRef(false);
  const openAsked = useEffectEvent(() => {
    router.replace(page, { scroll: false });
    void open();
  });
  useEffect(() => {
    if (!asked || opened.current) return;
    opened.current = true;
    openAsked();
  }, [asked]);
}
