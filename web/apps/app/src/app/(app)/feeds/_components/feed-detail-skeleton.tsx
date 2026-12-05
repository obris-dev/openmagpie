import { Skeleton } from "@magpie/ui";

import { PageFrame } from "../../_components/page-frame";

/** The detail's shape while the session resumes. */
export function FeedDetailSkeleton() {
  return (
    <PageFrame>
      <div className="space-y-2" role="status">
        <span className="sr-only">Loading feed…</span>
        <Skeleton className="h-4 w-12" />
        <Skeleton className="h-7 w-64" />
      </div>
      <Skeleton className="h-40 w-full" />
    </PageFrame>
  );
}
