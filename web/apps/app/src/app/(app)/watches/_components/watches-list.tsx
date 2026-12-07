"use client";

import { watchActions } from "@magpie/api-utils";
import type { WatchListItem, WatchListResponse } from "@magpie/schema";
import {
  EmptyState,
  StatusDot,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@magpie/ui";

import { activeStatus } from "@/app/_lib/status";
import { useKeysetList } from "@/app/_lib/use-keyset-list";
import { ListFooter } from "../../_components/list-footer";
import { PageFrame } from "../../_components/page-frame";
import { PageHeader } from "../../_components/page-header";
import { feedsLabel, stepsLabel } from "../_lib/summary";

const WATCH_NOUN = { one: "watch", many: "watches" };

/** The account's watches, newest first: the server's first page, then more by
 * keyset. Each row says which feeds it reads and what its steps do. */
export function WatchesList({ initialPage }: { initialPage: WatchListResponse }) {
  const list = useKeysetList<WatchListItem>(initialPage, (after) => watchActions.list(after));
  const watches = list.items ?? [];

  return (
    <PageFrame>
      <PageHeader title="Watches" description="What Magpie looks for in your feeds, and what it does with a match." />
      {watches.length === 0 ? (
        <EmptyState
          title="No watches yet"
          subtitle={
            <>
              A watch reads your feeds and acts on what matches. Create one with{" "}
              <code className="font-mono whitespace-nowrap">magpie watch create</code>.
            </>
          }
        />
      ) : (
        <div>
          <Table>
            <TableHead>
              <TableRow>
                <TableHeader>Name</TableHeader>
                <TableHeader className="hidden md:table-cell">Feeds</TableHeader>
                <TableHeader className="hidden md:table-cell">Steps</TableHeader>
                <TableHeader>Status</TableHeader>
              </TableRow>
            </TableHead>
            <TableBody>
              {watches.map((watch) => {
                const status = activeStatus(watch.is_active);
                const feeds = feedsLabel(watch.feeds ?? []);
                const steps = stepsLabel(watch.steps ?? []);
                return (
                  <TableRow key={watch.id}>
                    <TableCell className="w-full max-w-0">
                      <p className="truncate font-medium text-foreground">{watch.name}</p>
                      {/* Below md the Feeds and Steps columns fold into this
                          line, so a phone sees what a desktop row shows. */}
                      <p className="mt-0.5 flex flex-wrap gap-x-2 text-xs text-muted md:hidden">
                        <span>{feeds}</span>
                        <span aria-hidden>|</span>
                        <span>{steps}</span>
                      </p>
                    </TableCell>
                    <TableCell className="hidden max-w-56 truncate md:table-cell">{feeds}</TableCell>
                    <TableCell className="hidden max-w-72 truncate md:table-cell">{steps}</TableCell>
                    <TableCell>
                      <StatusDot label={status.label} tone={status.tone} />
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
          <ListFooter shown={watches.length} noun={WATCH_NOUN} {...list} />
        </div>
      )}
    </PageFrame>
  );
}
