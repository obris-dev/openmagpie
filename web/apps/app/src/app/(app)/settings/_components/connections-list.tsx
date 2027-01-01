"use client";

import { useEffect, useEffectEvent, useState } from "react";
import { EllipsisHorizontalIcon } from "@heroicons/react/20/solid";
import { connectionActions, isGone } from "@magpie/api-utils";
import type { ConnectionListResponse, ConnectionStatusListResponse, ConnectionWire } from "@magpie/schema";
import {
  Button,
  Dropdown,
  DropdownActionItem,
  DropdownButton,
  DropdownItem,
  DropdownMenu,
  EmptyState,
  MetaLine,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  cn,
  useNotification,
} from "@magpie/ui";

import { madeDefaultWrite } from "@/app/_lib/connection-form";
import { CONNECTION_KINDS_WEB, keepsADefault, type ListedConnectionKind } from "@/app/_lib/connection-kinds";
import { ensureOk } from "@/app/_lib/ensure-ok";
import { deletedTitle } from "@/app/_lib/form-copy";
import { ROW_ICON_BUTTON } from "@/app/_lib/icon-button";
import { connectionResourceOf } from "@/app/_lib/resource-kinds";
import { useDrawer } from "@/app/_lib/use-drawer";
import { useKeysetList } from "@/app/_lib/use-keyset-list";
import { ListFooter } from "../../_components/list-footer";
import { PAGE_WIDTH, PageFrame } from "../../_components/page-frame";
import { PageHeader } from "../../_components/page-header";
import { areaTitle, connectionArea } from "../_lib/settings-areas";
import { useConnectionStatuses } from "../_lib/use-connection-statuses";
import { useOpenAsked } from "../_lib/use-open-asked";
import { ConnectionStatusCell, StatusesReadFailed } from "./connection-status-cell";
import { COLUMN, CONNECTION_PAGES, columnsOf, type TextColumn } from "./connections";
import { DefaultDeleteDialog } from "./default-delete-dialog";
import { DeleteInUseDialog, useDeleteTarget } from "./delete-in-use-dialog";

/** A connection kind's Settings page (Settings | LLM | Connections, Settings |
 * Sending | Slack): the account's connections of `kind`, newest first (the server's
 * first page, then more by keyset), each with its kind's columns and how its
 * last check went (`/v1/connections/statuses`, read with the page on the
 * server and again after a change here; it calls no service). A name opens
 * its Edit drawer; a row's ⋯ edits it, checks it now or deletes it (refused
 * while a step uses it, which the dialog lists). A kind that keeps a default
 * marks it, can make another one the default, and can't delete the default
 * while others are left; the last can go unless steps on the default still
 * run on it. */
export function ConnectionsList<K extends ListedConnectionKind>({
  kind,
  initialPage,
  initialStatuses,
}: {
  kind: K;
  initialPage: ConnectionListResponse;
  /** Null when the server couldn't read the statuses. */
  initialStatuses: ConnectionStatusListResponse | null;
}) {
  const { Drawer } = CONNECTION_PAGES[kind];
  const columns = columnsOf(kind);
  const words = CONNECTION_KINDS_WEB[kind];
  const resource = connectionResourceOf(kind);
  const withDefault = keepsADefault(kind);
  const list = useKeysetList<ConnectionWire>(initialPage, (after) => connectionActions.listOfKind(kind, after));
  const connections = list.items ?? [];
  const drawer = useDrawer();
  const notify = useNotification();
  const [editing, setEditing] = useState<ConnectionWire | null>(null);
  const deleting = useDeleteTarget<ConnectionWire>();
  const { reload } = list;
  const statuses = useConnectionStatuses({ kind, initial: initialStatuses, listed: list.items, gone });
  // Another tab's save (a step's Add a connection) shows here too.
  const heard = useEffectEvent(() => reload());
  useEffect(() => resource.channel.on(() => heard()), [resource]);

  function create() {
    setEditing(null);
    drawer.show();
  }

  function edit(connection: ConnectionWire) {
    setEditing(connection);
    drawer.show();
  }

  // Opened from a step's Add a connection or Edit in Settings, in a new tab.
  useOpenAsked({ kind: resource, make: create, listed: connections, edit });

  function gone(connection: ConnectionWire) {
    notify({ title: deletedTitle(connection.name) });
    reload();
  }

  async function makeDefault(connection: ConnectionWire) {
    const failed = "Couldn't make it the default";
    // Sent as just read, so an edit made in another tab since isn't undone.
    const read = await connectionActions.get(connection.id);
    if (isGone(read)) return gone(connection);
    if (!ensureOk(read, notify, failed)) return;
    const res = await connectionActions.update(connection.id, madeDefaultWrite(kind, read.data));
    if (isGone(res)) return gone(connection);
    if (!ensureOk(res, notify, failed)) return;
    resource.channel.announce({ id: connection.id, created: false });
    reload();
  }

  const newButton = (
    <Button size="sm" onClick={create}>
      New connection
    </Button>
  );
  const own = columns.filter((column): column is TextColumn => column.type === COLUMN.TEXT);
  const others = connections.length > 1;
  const target = deleting.target?.record;

  return (
    <PageFrame width={PAGE_WIDTH.LIST}>
      <PageHeader title={areaTitle(connectionArea(kind))} actions={newButton} />
      {connections.length === 0 ? (
        <EmptyState title={words.empty.title} subtitle={words.empty.subtitle}>
          {newButton}
        </EmptyState>
      ) : (
        <div>
          {statuses.failed && (
            <StatusesReadFailed onRetry={() => void statuses.retry()} retrying={statuses.retrying} />
          )}
          <Table>
            <TableHead>
              <TableRow>
                <TableHeader>Name</TableHeader>
                {columns.map((column) =>
                  column.type === COLUMN.STATUS ? (
                    <TableHeader key={COLUMN.STATUS}>Status</TableHeader>
                  ) : (
                    <TableHeader key={column.key} className="hidden md:table-cell">
                      {column.header}
                    </TableHeader>
                  ),
                )}
                <TableHeader>
                  <span className="sr-only">Actions</span>
                </TableHeader>
              </TableRow>
            </TableHead>
            <TableBody>
              {connections.map((connection) => {
                const reported = statuses.of(connection.id);
                const texts = Object.fromEntries(own.map((column) => [column.key, column.text(connection, reported)]));
                return (
                  <TableRow key={connection.id}>
                    <TableCell className="w-full max-w-0">
                      <span className="flex min-w-0 items-center gap-2">
                        <button
                          type="button"
                          onClick={() => edit(connection)}
                          aria-haspopup="dialog"
                          className="truncate text-left font-medium text-foreground hover:underline"
                        >
                          {connection.name}
                        </button>
                        {withDefault && connection.is_default && (
                          <span className="shrink-0 rounded-sm border border-hairline px-1.5 text-xs text-muted">
                            Default
                          </span>
                        )}
                      </span>
                      {/* Below md the kind's own columns fold under the name. */}
                      <MetaLine
                        className="truncate text-xs text-muted md:hidden"
                        items={own
                          .map((column) => ({ key: column.key, content: texts[column.key] }))
                          .filter((item) => item.content)}
                      />
                    </TableCell>
                    {columns.map((column) =>
                      column.type === COLUMN.STATUS ? (
                        <TableCell key={COLUMN.STATUS}>
                          <ConnectionStatusCell status={statuses.statusOf(connection)} />
                        </TableCell>
                      ) : (
                        <TableCell
                          key={column.key}
                          className={cn("hidden truncate text-muted md:table-cell", column.className)}
                        >
                          <span title={texts[column.key]}>{texts[column.key]}</span>
                        </TableCell>
                      ),
                    )}
                    <TableCell className="w-0">
                      <Dropdown>
                        <DropdownButton className={ROW_ICON_BUTTON}>
                          <span className="sr-only">Actions for {connection.name}</span>
                          <EllipsisHorizontalIcon aria-hidden className="size-5" />
                        </DropdownButton>
                        <DropdownMenu className="w-44">
                          <DropdownItem onClick={() => edit(connection)}>Edit</DropdownItem>
                          {withDefault && (
                            <DropdownActionItem
                              action={{
                                label: "Make default",
                                off: connection.is_default ? "Already the default" : undefined,
                                onSelect: () => void makeDefault(connection),
                              }}
                            />
                          )}
                          <DropdownItem onClick={() => void statuses.checkNow(connection)}>Check now</DropdownItem>
                          <DropdownItem onClick={() => deleting.ask(connection)} className="text-danger">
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
          <ListFooter shown={connections.length} noun={resource.noun} {...list} />
        </div>
      )}
      {drawer.mounted && (
        <Drawer
          key={drawer.key}
          kind={kind}
          connection={editing ?? undefined}
          status={(editing && statuses.of(editing.id)) || null}
          first={connections.length === 0}
          open={drawer.open}
          onClose={drawer.close}
          afterLeave={drawer.afterLeave}
          onSaved={() => reload()}
          onGone={() => {
            drawer.close();
            if (editing) gone(editing);
            else reload();
          }}
        />
      )}
      {target && withDefault && target.is_default && others ? (
        <DefaultDeleteDialog
          key={`delete-${deleting.target?.opening}`}
          name={target.name}
          open={deleting.open}
          onClose={deleting.close}
        />
      ) : (
        target && (
          <DeleteInUseDialog
            key={`delete-${deleting.target?.opening}`}
            kind={resource}
            id={target.id}
            name={target.name}
            open={deleting.open}
            onClose={deleting.close}
            onDeleted={() => reload()}
            last={!others}
          />
        )
      )}
    </PageFrame>
  );
}
