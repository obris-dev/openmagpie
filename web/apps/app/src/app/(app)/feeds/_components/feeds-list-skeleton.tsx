import { Skeleton } from "@magpie/ui";

import { PageFrame } from "../../_components/page-frame";
import { PageHeader } from "../../_components/page-header";

/** The list's shape while the session resumes or the first page loads. */
export function FeedsListSkeleton() {
  return (
    <PageFrame>
      <PageHeader title="Feeds" description="The places Magpie polls for new posts." />
      <div className="space-y-4" role="status">
        <span className="sr-only">Loading feeds…</span>
        {[0, 1, 2].map((row) => (
          <Skeleton key={row} className="h-5 w-full" />
        ))}
      </div>
    </PageFrame>
  );
}
