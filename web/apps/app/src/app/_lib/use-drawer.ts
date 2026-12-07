"use client";

import { useState } from "react";

/** Where a drawer is: closed (unmounted), open, or sliding out (still
 * mounted until the Drawer's `afterLeave`). */
const DRAWER_STATE = { CLOSED: "closed", OPEN: "open", LEAVING: "leaving" } as const;
type DrawerState = (typeof DRAWER_STATE)[keyof typeof DRAWER_STATE];

/** A drawer that mounts its content only while wanted, so each opening
 * starts fresh: `mounted` while open or still sliding out, `open` while
 * shown. Close with `close`; pass `afterLeave` to the Drawer, which unmounts
 * once the slide-out has finished. Put `key` on the drawer: reopening while
 * it still slides out (still mounted) then starts a new form, not the last
 * one. */
export function useDrawer() {
  const [state, setState] = useState<DrawerState>(DRAWER_STATE.CLOSED);
  const [openings, setOpenings] = useState(0);
  return {
    mounted: state !== DRAWER_STATE.CLOSED,
    open: state === DRAWER_STATE.OPEN,
    key: openings,
    show: () => {
      setOpenings((count) => count + 1);
      setState(DRAWER_STATE.OPEN);
    },
    close: () => setState((current) => (current === DRAWER_STATE.OPEN ? DRAWER_STATE.LEAVING : current)),
    afterLeave: () => setState(DRAWER_STATE.CLOSED),
  };
}
