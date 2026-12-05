"use client";

import { useState } from "react";
import { feedActions } from "@magpie/api-utils";
import type { SourceListResponse, SourceWire } from "@magpie/schema";
import {
  Button,
  Checkbox,
  ConfirmDialog,
  EmptyState,
  Skeleton,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  formatCount,
  useNotification,
} from "@magpie/ui";

import { ensureOk } from "@/app/_lib/ensure-ok";
import { useKeysetList } from "@/app/_lib/use-keyset-list";
import { ListFooter } from "../../_components/list-footer";
import { useFeed, useUpdateFeed } from "../_lib/feed-context";
import { sourceKindLabel } from "../_lib/format";
import { AddSourcesDialog } from "./add-sources-dialog";
import { SeekDialog, type SeekTarget } from "./seek-dialog";

const SOURCE_NOUN = { one: "source", many: "sources" };

function Tags({ source }: { source: SourceWire }) {
  const tags = Object.entries(source.meta ?? {});
  if (tags.length === 0) return null;
  return (
    <span className="flex flex-wrap gap-1">
      {tags.map(([key, value]) => (
        <span key={key} className="whitespace-nowrap rounded-sm bg-wash px-1.5 py-0.5 text-xs">
          {key}: {value}
        </span>
      ))}
    </span>
  );
}

/** The Sources tab: where the feed polls, in the order the sources were
 * added, a page at a time. Sources are added (a batch, in a dialog) and
 * removed (select rows), never edited; the one change to a source is moving
 * where its polling picks up. */
export function FeedSourcesList({ initialSources }: { initialSources: SourceListResponse | null }) {
  const feed = useFeed();
  const updateFeed = useUpdateFeed();
  const notify = useNotification();
  const list = useKeysetList<SourceWire>(initialSources, (after) => feedActions.sources(feed.id, after));
  const { items: sources, failed } = list;
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [adding, setAdding] = useState(false);
  const [removing, setRemoving] = useState(false);
  const [confirmRemove, setConfirmRemove] = useState(false);
  const [seek, setSeek] = useState<SeekTarget | null>(null);
  // A Tags column only when some source carries tags; an empty column is noise.
  const anyTags = (sources ?? []).some((source) => Object.keys(source.meta ?? {}).length > 0);
  const shown = sources ?? [];
  const allShownSelected = shown.length > 0 && shown.every((source) => selected.has(source.id));

  function toggle(id: string) {
    setSelected((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  function changed(sourceCount: number) {
    updateFeed({ ...feed, source_count: sourceCount });
    setSelected(new Set());
    list.reload();
  }

  async function remove() {
    setRemoving(true);
    const res = await feedActions.removeSources(feed.id, [...selected]);
    setRemoving(false);
    if (!ensureOk(res, notify, "Couldn't remove the sources")) return;
    setConfirmRemove(false);
    notify({ title: `Removed ${formatCount(res.data.removed)} ${res.data.removed === 1 ? "source" : "sources"}` });
    changed(res.data.source_count);
  }

  return (
    <div>
      <div className="flex min-h-12 flex-wrap items-center justify-between gap-2 py-3">
        <p className="text-sm text-muted" aria-live="polite">
          {selected.size > 0 ? `${formatCount(selected.size)} selected` : ""}
        </p>
        <div className="flex items-center gap-2">
          {selected.size > 0 ? (
            <Button variant="outline" size="sm" onClick={() => setConfirmRemove(true)}>
              Remove {formatCount(selected.size)}
            </Button>
          ) : (
            feed.source_count > 0 && (
              <Button
                variant="outline"
                size="sm"
                onClick={() => setSeek({ kind: "feed", feedId: feed.id, count: feed.source_count })}
              >
                Move all positions
              </Button>
            )
          )}
          <Button size="sm" onClick={() => setAdding(true)}>
            Add sources
          </Button>
        </div>
      </div>
      {sources === null && !failed && (
        <div className="space-y-3 pt-1" role="status">
          <span className="sr-only">Loading sources…</span>
          <Skeleton className="h-5 w-full" />
          <Skeleton className="h-5 w-2/3" />
        </div>
      )}
      {sources !== null && sources.length === 0 && (
        <EmptyState title="No sources yet" subtitle="A feed polls its sources: subreddits, RSS, Hacker News, YouTube and more.">
          <Button size="sm" onClick={() => setAdding(true)}>
            Add sources
          </Button>
        </EmptyState>
      )}
      {sources !== null && sources.length > 0 && (
        <Table>
          <TableHead>
            <TableRow>
              <TableHeader className="w-8">
                <Checkbox
                  aria-label="Select every source shown"
                  checked={allShownSelected}
                  onChange={() => setSelected(allShownSelected ? new Set() : new Set(shown.map((source) => source.id)))}
                />
              </TableHeader>
              <TableHeader>Source</TableHeader>
              <TableHeader className="hidden md:table-cell">Kind</TableHeader>
              {anyTags && <TableHeader className="hidden md:table-cell">Tags</TableHeader>}
              <TableHeader>
                <span className="sr-only">Polling position</span>
              </TableHeader>
            </TableRow>
          </TableHead>
          <TableBody>
            {sources.map((source) => (
              <TableRow key={source.id}>
                <TableCell>
                  <Checkbox
                    aria-label={`Select ${source.display}`}
                    checked={selected.has(source.id)}
                    onChange={() => toggle(source.id)}
                  />
                </TableCell>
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
                <TableCell>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => setSeek({ kind: "source", sourceId: source.id, display: source.display })}
                  >
                    Move<span className="sr-only"> polling position for {source.display}</span>
                  </Button>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
      <ListFooter shown={sources?.length ?? 0} total={feed.source_count} noun={SOURCE_NOUN} {...list} />
      <AddSourcesDialog feedId={feed.id} open={adding} onClose={() => setAdding(false)} onAdded={changed} />
      <ConfirmDialog
        open={confirmRemove}
        onClose={() => setConfirmRemove(false)}
        title={`Remove ${formatCount(selected.size)} ${selected.size === 1 ? "source" : "sources"}?`}
        confirmLabel="Remove"
        busyLabel="Removing…"
        busy={removing}
        onConfirm={() => void remove()}
      >
        <p>
          The feed stops polling {selected.size === 1 ? "it" : "them"} and {selected.size === 1 ? "its" : "their"} polling
          position is dropped. Items already collected stay. Adding a source back starts it from now.
        </p>
      </ConfirmDialog>
      {seek && <SeekDialog target={seek} open onClose={() => setSeek(null)} />}
    </div>
  );
}
