import { Skeleton } from "@magpie/ui";

import { FeedsPageFrame } from "./feeds-page-frame";

/** The list's shape while the session resumes or the first page loads. */
export function FeedsListSkeleton() {
  return (
    <FeedsPageFrame>
      <h1 className="text-2xl font-bold text-foreground">Feeds</h1>
      <div className="space-y-3 rounded-lg bg-surface p-6 shadow" role="status">
        <span className="sr-only">Loading feeds…</span>
        {[0, 1, 2].map((row) => (
          <Skeleton key={row} className="h-5 w-full" />
        ))}
      </div>
    </FeedsPageFrame>
  );
}
