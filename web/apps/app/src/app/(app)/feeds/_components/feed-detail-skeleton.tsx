import { Skeleton } from "@magpie/ui";

import { FeedsPageFrame } from "./feeds-page-frame";

/** The detail's shape while the session resumes. */
export function FeedDetailSkeleton() {
  return (
    <FeedsPageFrame>
      <div className="space-y-3" role="status">
        <span className="sr-only">Loading feed…</span>
        <Skeleton className="h-4 w-24" />
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-4 w-96 max-w-full" />
      </div>
      <Skeleton className="h-40 w-full" />
    </FeedsPageFrame>
  );
}
