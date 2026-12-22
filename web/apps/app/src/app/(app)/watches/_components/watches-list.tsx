"use client";

import { useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { EllipsisHorizontalIcon } from "@heroicons/react/20/solid";
import { NEW_PARAM, watchActions, webRoutes } from "@magpie/api-utils";
import type { WatchListResponse, WatchWire } from "@magpie/schema";
import {
  Button,
  Dropdown,
  DropdownButton,
  DropdownItem,
  DropdownMenu,
  EmptyState,
  StatusDot,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@magpie/ui";

import { ROW_ICON_BUTTON } from "@/app/_lib/icon-button";
import { activeStatus } from "@/app/_lib/status";
import { useDrawer } from "@/app/_lib/use-drawer";
import { useKeysetList } from "@/app/_lib/use-keyset-list";
import { useOpenOnLoad } from "@/app/_lib/use-open-on-load";
import { ListFooter } from "../../_components/list-footer";
import { PAGE_WIDTH, PageFrame } from "../../_components/page-frame";
import { PageHeader } from "../../_components/page-header";
import { DeleteWatchDialog } from "./delete-watch-dialog";
import { WatchDrawer } from "./watch-drawer";

const WATCH_NOUN = { one: "watch", many: "watches" };

/** The account's watches, newest first: the server's first page, then more by
 * keyset. A row is for finding a watch and seeing whether it's on; what it
 * reads and does lives one click in, on its page. */
export function WatchesList({ initialPage }: { initialPage: WatchListResponse }) {
  const list = useKeysetList<WatchWire>(initialPage, (after) => watchActions.list(after));
  const watches = list.items ?? [];
  // The watch a row's menu is deleting (asked first).
  const [deleting, setDeleting] = useState<WatchWire | null>(null);
  const drawer = useDrawer();
  // Opened from Activity's guide (`?new=1`): the New watch drawer at once.
  const params = useSearchParams();
  useOpenOnLoad(params.get(NEW_PARAM) !== null, drawer.show, webRoutes.watches);
  const create = (
    <Button size="sm" onClick={drawer.show}>
      New watch
    </Button>
  );

  return (
    <PageFrame width={PAGE_WIDTH.LIST}>
      <PageHeader
        title="Watches"
        description="What Magpie looks for in your feeds, and what it does with a match."
        actions={create}
      />
      {watches.length === 0 ? (
        <EmptyState title="No watches yet">{create}</EmptyState>
      ) : (
        <div>
          <Table>
            <TableHead>
              <TableRow>
                <TableHeader>Name</TableHeader>
                <TableHeader>Status</TableHeader>
                <TableHeader>
                  <span className="sr-only">Actions</span>
                </TableHeader>
              </TableRow>
            </TableHead>
            <TableBody>
              {watches.map((watch) => {
                const status = activeStatus(watch.is_active);
                return (
                  <TableRow key={watch.id}>
                    <TableCell className="w-full max-w-0">
                      <Link
                        href={webRoutes.watch(watch.id)}
                        className="block truncate font-medium text-foreground hover:underline"
                      >
                        {watch.name}
                      </Link>
                    </TableCell>
                    <TableCell>
                      <StatusDot label={status.label} tone={status.tone} />
                    </TableCell>
                    <TableCell className="w-0">
                      <Dropdown>
                        <DropdownButton className={ROW_ICON_BUTTON}>
                          <span className="sr-only">Actions for {watch.name}</span>
                          <EllipsisHorizontalIcon aria-hidden className="size-5" />
                        </DropdownButton>
                        <DropdownMenu className="w-40">
                          <DropdownItem onClick={() => setDeleting(watch)} className="text-danger">
                            Delete
                          </DropdownItem>
                        </DropdownMenu>
                      </Dropdown>
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
          <ListFooter shown={watches.length} noun={WATCH_NOUN} {...list} />
        </div>
      )}
      {deleting && (
        <DeleteWatchDialog
          watch={deleting}
          open
          onClose={() => setDeleting(null)}
          onDeleted={() => list.reload()}
        />
      )}
      {drawer.mounted && (
        <WatchDrawer key={drawer.key} open={drawer.open} onClose={drawer.close} afterLeave={drawer.afterLeave} />
      )}
    </PageFrame>
  );
}
