"use client";

import { useCallback, useEffect, useEffectEvent, useState } from "react";

/** Where a read stands: loading, read (`data`), or not read (`failure`, what
 * went wrong when the reader says). */
export const READ = { LOADING: "loading", OK: "ok", ERROR: "error" } as const;

export type Read<T, F = undefined> =
  | { status: typeof READ.LOADING }
  | { status: typeof READ.OK; data: T }
  | { status: typeof READ.ERROR; failure: F };

/** A read the form needs, for `key` (nothing while it's null), made again
 * when the key changes. `load` answers with the read, or null when the
 * session is over (it redirected); `again` is true when asked for anew, so
 * a reader that keeps answers reads past them. `retry` reads again from
 * loading (after a failure); `refresh` reads again keeping what's shown
 * until the answer (Check again, a tab shown again). */
export function useRead<T, F = undefined>(
  key: string | null,
  load: (again: boolean) => Promise<Read<T, F> | null>,
): { read: Read<T, F>; retry: () => void; refresh: () => void } {
  const [read, setRead] = useState<Read<T, F>>({ status: READ.LOADING });
  // How often this key was asked for anew.
  const [asked, setAsked] = useState<{ key: string | null; times: number }>({ key, times: 0 });
  const times = asked.key === key ? asked.times : 0;
  const loadNow = useEffectEvent(load);

  useEffect(() => {
    if (key === null) return;
    let live = true;
    void (async () => {
      const next = await loadNow(times > 0);
      if (live && next) setRead(next);
    })();
    return () => {
      live = false;
    };
  }, [key, times]);

  const askAgain = useCallback(
    () => setAsked((prior) => ({ key, times: (prior.key === key ? prior.times : 0) + 1 })),
    [key],
  );
  const retry = useCallback(() => {
    setRead({ status: READ.LOADING });
    askAgain();
  }, [askAgain]);
  return { read, retry, refresh: askAgain };
}
