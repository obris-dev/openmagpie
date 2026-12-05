"use client";

import { useSyncExternalStore } from "react";
import { RelativeTime } from "@magpie/ui";

const neverChanges = () => () => {};

/** When the next poll is due: "in 4m" ahead, "Due now" once that moment has
 * passed (the scheduler runs it on its next tick). Decided in the browser,
 * after hydration, since the server can't know when the page is read. */
export function NextPoll({ iso }: { iso: string }) {
  const due = useSyncExternalStore(
    neverChanges,
    () => Date.parse(iso) <= Date.now(),
    () => false,
  );
  return due ? <span>Due now</span> : <RelativeTime iso={iso} />;
}
