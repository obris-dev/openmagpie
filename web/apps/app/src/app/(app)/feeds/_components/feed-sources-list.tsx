"use client";

import { feedActions } from "@magpie/api-utils";
import type { SourceListResponse, SourceWire } from "@magpie/schema";
import {
  EmptyState,
  Skeleton,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@magpie/ui";

import { useKeysetList } from "@/app/_lib/use-keyset-list";
import { ListFooter } from "../../_components/list-footer";
import { useFeed } from "../_lib/feed-context";
import { sourceKindLabel } from "../_lib/format";

const SOURCE_NOUN = { one: "source", many: "sources" };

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

/** The Sources tab: where the feed polls, in the order the sources were
 * added, a page at a time. */
export function FeedSourcesList({ initialSources }: { initialSources: SourceListResponse | null }) {
  const feed = useFeed();
  const list = useKeysetList<SourceWire>(initialSources, (after) => feedActions.sources(feed.id, after));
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
                Add them with <code className="font-mono text-foreground">magpie feed source set --feed {feed.id}</code>.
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
                    <Tags source={source} />
                  </div>
                </TableCell>
                <TableCell className="hidden whitespace-nowrap md:table-cell">
                  {sourceKindLabel(source.spec.kind)}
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
      <ListFooter shown={sources?.length ?? 0} total={feed.source_count} noun={SOURCE_NOUN} {...list} />
    </div>
  );
}
