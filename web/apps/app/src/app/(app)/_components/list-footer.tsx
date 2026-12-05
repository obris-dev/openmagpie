"use client";

import type { ReactNode } from "react";
import { Button, formatCount } from "@magpie/ui";

export type Noun = { one: string; many: string };

function counted(count: number, noun: Noun): string {
  return `${formatCount(count)} ${count === 1 ? noun.one : noun.many}`;
}

/** Under a paged list (see DESIGN.md, "List"): while more rows exist, how far
 * through the list you are on the left and "Show more" on the right. Once
 * everything is shown the list simply ends, unless it has an `endNote` that
 * says why it ends where it does. A failed read retries inline. */
export function ListFooter({
  shown,
  total,
  noun,
  hasMore,
  loading,
  failed,
  retry,
  loadMore,
  endNote,
}: {
  shown: number;
  total?: number;
  noun: Noun;
  hasMore: boolean;
  loading: boolean;
  failed: boolean;
  retry: () => void;
  loadMore: () => void;
  endNote?: ReactNode;
}) {
  if (failed) {
    return (
      <div className="flex items-center justify-between gap-3 border-t border-hairline py-3 text-sm">
        <p className="text-danger">The {noun.many} couldn&apos;t be loaded.</p>
        <Button variant="outline" size="sm" loading={loading} onClick={retry}>
          Retry
        </Button>
      </div>
    );
  }
  if (shown === 0) return null;
  if (!hasMore) {
    return endNote ? <p className="border-t border-hairline pt-3 text-sm text-muted">{endNote}</p> : null;
  }
  return (
    <div className="flex items-center justify-between gap-3 border-t border-hairline pt-3 text-sm">
      <p className="text-muted" aria-live="polite">
        {total === undefined ? counted(shown, noun) : `${formatCount(shown)} of ${counted(total, noun)}`}
      </p>
      <Button variant="outline" size="sm" loading={loading} onClick={loadMore}>
        {loading ? "Loading…" : "Show more"}
      </Button>
    </div>
  );
}
