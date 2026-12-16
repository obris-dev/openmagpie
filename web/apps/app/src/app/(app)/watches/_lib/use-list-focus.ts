"use client";

import { useEffect, useState } from "react";

/** Where the focus goes as a list inside a step changes: into the row just
 * added (`added`, its key; the row's first box takes `autoFocus` when it's
 * this one), and to the list's "Add" (id `addId`) after a remove, since the
 * pressed × goes with its row. The move waits for the list to draw: at a
 * cap, "Add" only comes back with the remove. */
export function useListFocus(addId: string) {
  const [added, setAdded] = useState<string | null>(null);
  const [removed, setRemoved] = useState(0);
  useEffect(() => {
    if (removed) document.getElementById(addId)?.focus();
  }, [removed, addId]);
  return {
    added,
    onAdded: setAdded,
    onRemoved: () => setRemoved((count) => count + 1),
  };
}
