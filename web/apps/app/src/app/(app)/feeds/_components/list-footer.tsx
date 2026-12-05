"use client";

import { Button } from "@magpie/ui";

/** Under a paged list: an inline retry when a read failed, else "Load more"
 * while there are more pages. */
export function ListFooter({
  noun,
  failed,
  hasMore,
  loading,
  retry,
  loadMore,
}: {
  noun: string;
  failed: boolean;
  hasMore: boolean;
  loading: boolean;
  retry: () => void;
  loadMore: () => void;
}) {
  if (failed) {
    return (
      <div className="flex items-center justify-between gap-3 border-t border-hairline py-3 text-sm">
        <p className="text-danger">{noun} couldn&apos;t be loaded.</p>
        <Button variant="outline" size="sm" loading={loading} onClick={retry}>
          Retry
        </Button>
      </div>
    );
  }
  if (!hasMore) return null;
  return (
    <div className="border-t border-hairline pt-3">
      <Button variant="outline" size="sm" loading={loading} onClick={loadMore}>
        {loading ? "Loading…" : "Load more"}
      </Button>
    </div>
  );
}
