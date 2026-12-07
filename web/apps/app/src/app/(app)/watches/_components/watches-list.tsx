"use client";

import { watchActions } from "@magpie/api-utils";
import type { WatchListResponse, WatchWire } from "@magpie/schema";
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
import { PAGE_WIDTH, PageFrame } from "../../_components/page-frame";
import { PageHeader } from "../../_components/page-header";

const WATCH_NOUN = { one: "watch", many: "watches" };

/** The account's watches, newest first: the server's first page, then more by
 * keyset. A row is for finding a watch and seeing whether it's on; what it
 * reads and does lives one click in. */
export function WatchesList({ initialPage }: { initialPage: WatchListResponse }) {
  const list = useKeysetList<WatchWire>(initialPage, (after) => watchActions.list(after));
  const watches = list.items ?? [];

  return (
    <PageFrame width={PAGE_WIDTH.LIST}>
      <PageHeader title="Watches" description="What Magpie looks for in your feeds, and what it does with a match." />
      {watches.length === 0 ? (
        <EmptyState
          title="No watches yet"
          subtitle={
            <>
              Create one with <code className="font-mono whitespace-nowrap">magpie watch create</code>.
            </>
          }
        />
      ) : (
        <div>
          <Table>
            <TableHead>
              <TableRow>
                <TableHeader>Name</TableHeader>
                <TableHeader>Status</TableHeader>
              </TableRow>
            </TableHead>
            <TableBody>
              {watches.map((watch) => {
                const status = activeStatus(watch.is_active);
                return (
                  <TableRow key={watch.id}>
                    <TableCell className="w-full max-w-0">
                      <p className="truncate font-medium text-foreground">{watch.name}</p>
                    </TableCell>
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
