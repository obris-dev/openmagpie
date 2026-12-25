"use client";

import { useEffect, useId, useRef, useState } from "react";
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
import { useDrawer } from "@/app/_lib/use-drawer";
import { useKeysetList } from "@/app/_lib/use-keyset-list";
import { ListFooter } from "../../_components/list-footer";
import { useEditFeed, useFeed, useSourcesVersion, useUpdateFeed } from "../_lib/feed-context";
import { DEFAULT_RETENTION_DAYS } from "../_lib/feed-form";
import { sourceKindLabel } from "../_lib/format";
import { RESYNC_OFF, allSourcesDisplay } from "../_lib/resync";
import { SeekDrawer, type SeekTarget } from "./seek-drawer";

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
 * added, a page at a time. Sources are added and changed in the feed's edit
 * drawer (Edit, in the header). Here, selecting rows brings up what can be
 * done to them: resync them from a time, or remove them. "Select
 * all" reaches every source, past the page shown. */
export function FeedSourcesList({ initialSources }: { initialSources: SourceListResponse | null }) {
  const feed = useFeed();
  const editFeed = useEditFeed();
  const updateFeed = useUpdateFeed();
  const notify = useNotification();
  const resyncOffId = useId();
  const list = useKeysetList<SourceWire>(initialSources, (after) => feedActions.sources(feed.id, after));
  const { items: sources, failed } = list;
  const [selected, setSelected] = useState<Set<string>>(new Set());
  // Every source the feed has, not just the rows shown.
  const [everySource, setEverySource] = useState(false);
  const sourcesVersion = useSourcesVersion();
  const shownVersion = useRef(sourcesVersion);
  const [removing, setRemoving] = useState(false);
  const [confirmRemove, setConfirmRemove] = useState(false);
  // What's being resynced, kept while its drawer slides out.
  const [seek, setSeek] = useState<SeekTarget | null>(null);
  const seeker = useDrawer();
  function openSeek(target: SeekTarget) {
    setSeek(target);
    seeker.show();
  }
  // A Tags column only when some source carries tags; an empty column is noise.
  const anyTags = (sources ?? []).some((source) => Object.keys(source.meta ?? {}).length > 0);
  const shown = sources ?? [];
  const allShownSelected = shown.length > 0 && shown.every((source) => selected.has(source.id));

  const count = everySource ? feed.source_count : selected.size;
  const moreThanShown = feed.source_count > shown.length;

  function clearSelection() {
    setSelected(new Set());
    setEverySource(false);
  }

  // The edit drawer changed the sources: what was selected may be gone, so
  // start over (set while rendering, React's pattern for state that resets
  // when an input changes).
  const [selectedIn, setSelectedIn] = useState(sourcesVersion);
  if (selectedIn !== sourcesVersion) {
    setSelectedIn(sourcesVersion);
    clearSelection();
  }

  function selectShown(on: boolean) {
    setEverySource(false);
    setSelected(on ? new Set(shown.map((source) => source.id)) : new Set());
  }

  function seekSelected() {
    if (everySource) {
      openSeek({ feedId: feed.id, display: allSourcesDisplay(feed.source_count) });
      return;
    }
    const ids = [...selected];
    const only = ids.length === 1 ? shown.find((source) => source.id === ids[0]) : undefined;
    openSeek({ feedId: feed.id, ids, display: only ? only.display : `${formatCount(ids.length)} sources` });
  }

  function toggle(id: string) {
    setEverySource(false);
    setSelected((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  // The edit drawer changed the sources: read them again.
  useEffect(() => {
    if (shownVersion.current === sourcesVersion) return;
    shownVersion.current = sourcesVersion;
    list.reload();
  }, [sourcesVersion, list]);

  function changed(sourceCount: number) {
    updateFeed({ ...feed, source_count: sourceCount });
    clearSelection();
    list.reload();
  }

  async function remove() {
    setRemoving(true);
    const res = await feedActions.removeSources(feed.id, everySource ? { all: true } : { ids: [...selected] });
    setRemoving(false);
    if (!ensureOk(res, notify, "Couldn't remove the sources")) return;
    setConfirmRemove(false);
    notify({ title: `Removed ${formatCount(res.data.removed)} ${res.data.removed === 1 ? "source" : "sources"}` });
    changed(res.data.source_count);
  }

  return (
    <div>
      {/* Actions appear with a selection; until then, a line on how to get them. */}
      <div className="flex min-h-8 flex-wrap items-center justify-between gap-2 pb-3">
        {count > 0 ? (
          // "2 selected | Select all 40 | Clear": a meta line, so pipes between.
          <p className="flex flex-wrap items-center gap-x-2 text-sm text-foreground" aria-live="polite">
            {everySource ? `All ${formatCount(count)} selected` : `${formatCount(count)} selected`}
            {allShownSelected && moreThanShown && !everySource && (
              <>
                <span aria-hidden className="text-muted">
                  |
                </span>
                <button type="button" onClick={() => setEverySource(true)} className="font-medium text-accent hover:underline">
                  Select all {formatCount(feed.source_count)}
                </button>
              </>
            )}
            <span aria-hidden className="text-muted">
              |
            </span>
            <button type="button" onClick={clearSelection} className="text-muted hover:text-foreground hover:underline">
              Clear
            </button>
          </p>
        ) : (
          <p className="text-sm text-muted" aria-live="polite">
            {feed.source_count === 0 ? "" : "Select sources to resync or remove them."}
          </p>
        )}
        {count > 0 && (
          <div className="flex flex-wrap items-center justify-end gap-2">
            {/* A paused feed takes no resync: resuming starts from now and
                would undo it (the server refuses with a 409). The button stays
                put and focusable, off, with the reason beside it, as the
                header's. */}
            {!feed.is_active && (
              <span id={resyncOffId} className="text-xs text-muted">
                {RESYNC_OFF.PAUSED}
              </span>
            )}
            <Button
              variant="outline"
              size="sm"
              onClick={feed.is_active ? seekSelected : undefined}
              aria-disabled={feed.is_active ? undefined : true}
              aria-describedby={feed.is_active ? undefined : resyncOffId}
              className={feed.is_active ? undefined : "opacity-50"}
            >
              Resync from…
            </Button>
            <Button variant="outline" size="sm" onClick={() => setConfirmRemove(true)}>
              Remove
            </Button>
          </div>
        )}
      </div>
      {sources === null && !failed && (
        <div className="space-y-3 pt-1" role="status">
          <span className="sr-only">Loading sources…</span>
          <Skeleton className="h-5 w-full" />
          <Skeleton className="h-5 w-2/3" />
        </div>
      )}
      {sources !== null && sources.length === 0 && (
        <EmptyState
          title="No sources yet"
          subtitle="A feed polls its sources: subreddits, RSS, Hacker News, YouTube and more."
        >
          <Button size="sm" onClick={editFeed}>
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
                  onChange={() => selectShown(!allShownSelected)}
                />
              </TableHeader>
              <TableHeader>Source</TableHeader>
              <TableHeader className="hidden md:table-cell">Kind</TableHeader>
              {anyTags && <TableHeader className="hidden md:table-cell">Tags</TableHeader>}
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
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
      <ListFooter shown={sources?.length ?? 0} total={feed.source_count} noun={SOURCE_NOUN} {...list} />
      <ConfirmDialog
        open={confirmRemove}
        onClose={() => setConfirmRemove(false)}
        title={`Remove ${formatCount(count)} ${count === 1 ? "source" : "sources"}?`}
        confirmLabel="Remove"
        busyLabel="Removing…"
        busy={removing}
        onConfirm={() => void remove()}
      >
        <p>Items already collected stay. Adding a source back collects from then.</p>
      </ConfirmDialog>
      {seeker.mounted && seek && (
        <SeekDrawer
          key={seeker.key}
          target={seek}
          retentionDays={feed.data?.retention_days ?? DEFAULT_RETENTION_DAYS}
          open={seeker.open}
          onClose={seeker.close}
          afterLeave={seeker.afterLeave}
        />
      )}
    </div>
  );
}
