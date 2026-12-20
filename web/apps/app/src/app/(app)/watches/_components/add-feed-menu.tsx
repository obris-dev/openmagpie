"use client";

import { useEffect, useState } from "react";
import { RESULT, feedActions } from "@magpie/api-utils";
import type { FeedListItem } from "@magpie/schema";
import { SearchMenu, formatCount, type ButtonVariant } from "@magpie/ui";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { ReadFailed } from "../../_components/read-failed";
import { FEEDS_UNREAD, FEED_SEARCH, feedSearchLine, type FeedSearchStatus } from "../_lib/add-feed-menu";

/** How long typing pauses before the search runs. */
const SEARCH_DELAY_MS = 200;

/** A feed as a watch's picker holds it: enough to list and remove it. */
export type PickedFeed = { id: string; name: string; source_count?: number };

/** "+ Add a feed": a menu that searches the account's feeds by name (the
 * server's `?q=`) while it's open, leaving out the ones already picked.
 * Picking one hands it over. One page per search: people type to narrow, and
 * the menu says so when this page is all picked but more exist. */
export function AddFeedMenu({
  id,
  picked,
  onPick,
  variant,
}: {
  /** The button's id, for a form's label. */
  id?: string;
  picked: readonly PickedFeed[];
  onPick: (feed: PickedFeed) => void;
  variant?: ButtonVariant;
}) {
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const [found, setFound] = useState<FeedListItem[]>([]);
  const [more, setMore] = useState(false);
  const [status, setStatus] = useState<FeedSearchStatus>(FEED_SEARCH.LOADING);
  // Bumped by Retry: the same search again.
  const [attempt, setAttempt] = useState(0);

  // Search while the menu is open, as typing pauses; the last search wins.
  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    const timer = setTimeout(() => {
      async function search() {
        setStatus(FEED_SEARCH.LOADING);
        const res = await feedActions.search(query.trim(), null, controller.signal);
        if (controller.signal.aborted || redirectIfUnauthenticated(res)) return;
        if (res.status !== RESULT.OK) {
          setStatus(FEED_SEARCH.ERROR);
          return;
        }
        setFound(res.data.items ?? []);
        setMore(Boolean(res.data.next_cursor));
        setStatus(FEED_SEARCH.OK);
      }
      void search();
    }, SEARCH_DELAY_MS);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [query, open, attempt]);

  const taken = new Set(picked.map((feed) => feed.id));
  const choices = found
    .filter((feed) => !taken.has(feed.id))
    .map((feed) => ({
      key: feed.id,
      value: feed,
      content: (
        <span className="flex items-baseline justify-between gap-3">
          <span className="truncate">{feed.name}</span>
          <span className="shrink-0 text-xs text-muted tabular-nums">
            {formatCount(feed.source_count ?? 0)} {feed.source_count === 1 ? "source" : "sources"}
          </span>
        </span>
      ),
    }));

  return (
    <SearchMenu
      id={id}
      label="Add a feed"
      placeholder="Search feeds"
      noMatch={
        status === FEED_SEARCH.ERROR ? (
          <ReadFailed words={FEEDS_UNREAD} onRetry={() => setAttempt((count) => count + 1)} />
        ) : (
          feedSearchLine(
            status === FEED_SEARCH.OK
              ? { status, query: query.trim(), found: found.length, left: choices.length, more }
              : { status },
          )
        )
      }
      onOpenChange={setOpen}
      variant={variant}
      query={query}
      onQueryChange={setQuery}
      choices={choices}
      onPick={(feed) => onPick({ id: feed.id, name: feed.name, source_count: feed.source_count ?? 0 })}
    />
  );
}
