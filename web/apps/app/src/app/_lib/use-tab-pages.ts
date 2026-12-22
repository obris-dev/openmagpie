import { useEffect, useRef, useState } from "react";
import { RESULT, type ApiResult } from "@magpie/api-utils";

import { SLOW_READ_MS } from "./slow-read";

/** Each tab's first page, read once a visit, for tabs that switch in place
 * (`useSwitchInPlace`): a step's outcome tabs, Activity's figures. `prepare`
 * gets a tab ready to switch to (its first page, unless it was read this
 * visit); only a read slower than `SLOW_READ_MS` dims the list meanwhile
 * (`slow`). Every switch first ends the one before's dimming (its read is
 * dropped). A failed read still lets the tab switch: its list retries in
 * place. `key` undefined is a link that isn't one of the tabs. */
export function useTabPages<K, P>(
  initial: readonly [K, P] | null,
  read: (key: K, signal: AbortSignal) => Promise<ApiResult<P>>,
) {
  const [pages, setPages] = useState<Map<K, P>>(() => new Map(initial ? [initial] : []));
  const [slow, setSlow] = useState(false);
  const slowTimer = useRef<ReturnType<typeof setTimeout>>(undefined);
  useEffect(() => () => clearTimeout(slowTimer.current), []);

  async function prepare(key: K | undefined, signal: AbortSignal) {
    clearTimeout(slowTimer.current);
    setSlow(false);
    if (key === undefined || pages.has(key)) return;
    slowTimer.current = setTimeout(() => setSlow(true), SLOW_READ_MS);
    const res = await read(key, signal);
    // Dropped (a newer click, or the page left): the newer switch owns the
    // dimming now, and this read is thrown away.
    if (signal.aborted) return;
    clearTimeout(slowTimer.current);
    setSlow(false);
    if (res.status === RESULT.OK) setPages((had) => new Map(had).set(key, res.data));
  }

  return { pages, slow, prepare };
}
