"use client";

import { feedActions } from "@magpie/api-utils";
import type { SourceListResponse, SourceWire } from "@magpie/schema";
import {
  EmptyState,
  RelativeTime,
  Skeleton,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@magpie/ui";

import { useKeysetList } from "@/app/_lib/use-keyset-list";
import { sourceKindLabel } from "../_lib/format";
import { ListFooter } from "./list-footer";

function NewestPost({ source }: { source: SourceWire }) {
  return source.last_event_at ? <RelativeTime iso={source.last_event_at} /> : <span>No posts yet</span>;
}

function Tags({ source }: { source: SourceWire }) {
  const tags = Object.entries(source.meta ?? {});
  if (tags.length === 0) return null;
  return (
    <span className="flex flex-wrap gap-1">
      {tags.map(([key, value]) => (
        <span key={key} className="rounded-sm bg-wash px-1.5 py-0.5 text-xs">
          {key}: {value}
        </span>
      ))}
    </span>
  );
}

/** The Sources tab: where the feed polls, most recently active first (the
 * sources that never posted last), paged. */
export function FeedSourcesList({ feedId, initialSources }: { feedId: string; initialSources: SourceListResponse | null }) {
  const list = useKeysetList<SourceWire>(initialSources, (after) => feedActions.sources(feedId, after));
  const { items: sources, failed } = list;
  // A Tags column only when some source carries tags; an empty column is noise.
  const anyTags = (sources ?? []).some((source) => Object.keys(source.meta ?? {}).length > 0);

  return (
    <div>
      {sources === null && !failed && (
        <div className="space-y-3 pt-4" role="status">
          <span className="sr-only">Loading sources…</span>
          <Skeleton className="h-5 w-full" />
          <Skeleton className="h-5 w-2/3" />
        </div>
      )}
      {sources !== null && sources.length === 0 && (
        <div className="pt-4">
          <EmptyState
            title="No sources yet"
            subtitle={
              <>
                Add them with <code className="font-mono text-foreground">magpie feed source set --feed {feedId}</code>.
              </>
            }
          />
        </div>
      )}
      {sources !== null && sources.length > 0 && (
        <Table>
          <TableHead>
            <TableRow>
              <TableHeader>Source</TableHeader>
              <TableHeader className="hidden md:table-cell">Kind</TableHeader>
              <TableHeader className="hidden md:table-cell">Newest post</TableHeader>
              {anyTags && <TableHeader className="hidden md:table-cell">Tags</TableHeader>}
            </TableRow>
          </TableHead>
          <TableBody>
            {sources.map((source) => (
              <TableRow key={source.id}>
                <TableCell className="w-full max-w-0">
                  <p className="truncate font-medium text-foreground">{source.display}</p>
                  {/* Below md the other columns fold into this line, so a
                      phone sees everything a desktop row shows. */}
                  <div className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted md:hidden">
                    <span>{sourceKindLabel(source.spec.kind)}</span>
                    <span aria-hidden>|</span>
                    <NewestPost source={source} />
                    <Tags source={source} />
                  </div>
                </TableCell>
                <TableCell className="hidden whitespace-nowrap md:table-cell">
                  {sourceKindLabel(source.spec.kind)}
                </TableCell>
                <TableCell className="hidden whitespace-nowrap md:table-cell">
                  <NewestPost source={source} />
                </TableCell>
                {anyTags && (
                  <TableCell className="hidden md:table-cell">
                    <Tags source={source} />
                  </TableCell>
                )}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
      <ListFooter noun="Sources" {...list} />
    </div>
  );
}
