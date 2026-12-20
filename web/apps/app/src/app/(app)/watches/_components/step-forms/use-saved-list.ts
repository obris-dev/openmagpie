"use client";

import { useEffect, useEffectEvent, useRef, useState } from "react";
import { RESULT, isGone } from "@magpie/api-utils";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import type { ResourceKind } from "@/app/_lib/resource-kind";
import { NewSavedPick } from "./send-to-pick";

/** How many pages of saved things Send to reads (a page is the list's). */
const MAX_PAGES = 10;

/** What couldn't be read: the list (made from Settings still works), or only
 * the picked one, past the pages read (the list still shows), or the picked
 * one is gone (deleted elsewhere: no Retry, another is to be picked). Each
 * field says it in its own words. */
export const UNREAD = { LIST: "list", PICKED: "picked", GONE: "gone" } as const;
export type Unread = (typeof UNREAD)[keyof typeof UNREAD];

/** What a Send to reads of a kind (`ResourceKind`): a page of them, one by
 * id, and word of one saved in another tab. */
export type SavedSource<T extends { id: string }> = Pick<ResourceKind<T>, "list" | "get" | "channel">;

/** What a Send to says when its kind's list couldn't be read (made from
 * Settings still works), or only the one the step sends to, past the pages
 * read (the list still shows), both beside Retry; or that one was deleted. */
export function unreadWords(noun: ResourceKind["noun"], unread: Unread): string {
  switch (unread) {
    case UNREAD.LIST:
      return `Couldn't load your saved ${noun.many}.`;
    case UNREAD.PICKED:
      return `Couldn't load the saved ${noun.one} this step sends to.`;
    case UNREAD.GONE:
      return `The ${noun.one} this step sends to was deleted. Pick another.`;
  }
}

/** Every saved one, newest first (up to `MAX_PAGES`); null when a page of it
 * couldn't be read (a part would hide the rest). */
async function readAll<T extends { id: string }>(source: SavedSource<T>): Promise<T[] | null> {
  const found: T[] = [];
  let after: string | null = null;
  for (let page = 0; page < MAX_PAGES; page++) {
    const res = await source.list(after);
    if (redirectIfUnauthenticated(res) || res.status !== RESULT.OK) return null;
    found.push(...(res.data.items ?? []));
    after = res.data.next_cursor ?? null;
    if (!after) break;
  }
  return found;
}

/** A Send to's saved things (`source`), with `picked` (the one the step sends
 * to, null for none) read on its own when it's past the pages read. Read
 * again when this tab is shown and when another tab saves one; one made from
 * Settings after `openedNew` is picked (`onPick`, given the thing from the
 * read that holds it) once a read holds it, unless something else was chosen
 * first (`choseOther`). */
export function useSavedList<T extends { id: string }>(
  source: SavedSource<T>,
  picked: string | null,
  onPick: (picked: T) => void,
): {
  saved: T[];
  unread: Unread | null;
  retry: () => void;
  openedNew: () => void;
  choseOther: () => void;
  /** Put a fresher copy of one in the list, by its id (a signal's columns
   * Refresh just read); the next read replaces it as it does the rest. */
  replace: (one: T) => void;
} {
  const [saved, setSaved] = useState<T[]>([]);
  const [unread, setUnread] = useState<Unread | null>(null);
  // Each read's number: only the latest lands, so an earlier one finishing
  // last can't put back an older list.
  const latest = useRef(0);
  // Read the list again (Retry, after a read that failed).
  const reread = useRef<() => void>(() => {});
  const newPick = useRef(new NewSavedPick());

  // The one picked now, when the list read doesn't hold it.
  const unlisted = useEffectEvent((found: T[]) =>
    picked !== null && !found.some((one) => one.id === picked) ? picked : null,
  );
  const landed = useEffectEvent((found: T[] | null, pickedUnread: Unread | null) => {
    setUnread(found === null ? UNREAD.LIST : pickedUnread);
    if (found === null) return;
    setSaved(found);
    const pick = newPick.current.landed(found);
    if (pick) onPick(pick);
  });

  useEffect(() => {
    let live = true;
    async function refresh() {
      const read = ++latest.current;
      let found = await readAll(source);
      let pickedUnread: Unread | null = null;
      const missing = found && unlisted(found);
      if (found && missing) {
        const res = await source.get(missing);
        if (redirectIfUnauthenticated(res)) return;
        if (res.status === RESULT.OK) found = [...found, res.data];
        // Gone: said, another to pick. Unread: said, with Retry, the list kept.
        else pickedUnread = isGone(res) ? UNREAD.GONE : UNREAD.PICKED;
      }
      if (live && read === latest.current) landed(found, pickedUnread);
    }
    void refresh();
    reread.current = () => void refresh();
    const shown = () => {
      if (document.visibilityState === "visible") void refresh();
    };
    document.addEventListener("visibilitychange", shown);
    const stop = source.channel.on(({ id, created }) => {
      newPick.current.heard(id, created);
      void refresh();
    });
    return () => {
      live = false;
      document.removeEventListener("visibilitychange", shown);
      stop();
    };
  }, [source]);

  return {
    saved,
    unread,
    retry: () => reread.current(),
    openedNew: () => newPick.current.opened(),
    choseOther: () => newPick.current.choseOther(),
    replace: (one) => setSaved((now) => now.map((had) => (had.id === one.id ? one : had))),
  };
}
