"use client";

import { useEffect, useEffectEvent, useState } from "react";
import { EllipsisHorizontalIcon } from "@heroicons/react/20/solid";
import { connectionActions } from "@magpie/api-utils";
import type { ConnectionListResponse, ConnectionStatusListResponse, ConnectionWire } from "@magpie/schema";
import {
  Button,
  Dropdown,
  DropdownButton,
  DropdownItem,
  DropdownMenu,
  EmptyState,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  useNotification,
} from "@magpie/ui";

import { CONNECTION_NOUN } from "@/app/_lib/connection-form";
import { deletedTitle } from "@/app/_lib/form-copy";
import { ROW_ICON_BUTTON } from "@/app/_lib/icon-button";
import { SLACK_CONNECTION_RESOURCE } from "@/app/_lib/resource-kinds";
import { onSlackConnectionSaved } from "@/app/_lib/slack-connection-channel";
import { useDrawer } from "@/app/_lib/use-drawer";
import { useKeysetList } from "@/app/_lib/use-keyset-list";
import { ListFooter } from "../../../_components/list-footer";
import { PAGE_WIDTH, PageFrame } from "../../../_components/page-frame";
import { PageHeader } from "../../../_components/page-header";
import { ConnectionStatusCell, StatusesReadFailed } from "../../_components/connection-status-cell";
import { DeleteInUseDialog, useDeleteTarget } from "../../_components/delete-in-use-dialog";
import { SLACK_AREA, areaTitle } from "../../_lib/settings-areas";
import { useConnectionStatuses } from "../../_lib/use-connection-statuses";
import { useOpenAsked } from "../../_lib/use-open-asked";
import { SLACK_KIND } from "../_lib/slack-connection-form";
import { SlackConnectionDrawer } from "./slack-connection-drawer";

/** Settings | Slack: the account's Slack connections, newest first (the
 * server's first page, then more by keyset), each with the workspace and how
 * its last check went (`/v1/connections/statuses`, read with the page on the
 * server and again after a change here; it calls no service). A name opens
 * its Edit drawer; a row's ⋯ edits it, checks it now or deletes it (refused
 * while a step posts through it, which the dialog lists). */
export function SlackConnectionsList({
  initialPage,
  initialStatuses,
}: {
  initialPage: ConnectionListResponse;
  /** Null when the server couldn't read the statuses. */
  initialStatuses: ConnectionStatusListResponse | null;
}) {
  const list = useKeysetList<ConnectionWire>(initialPage, (after) => connectionActions.listOfKind(SLACK_KIND, after));
  const connections = list.items ?? [];
  const drawer = useDrawer();
  const notify = useNotification();
  const [editing, setEditing] = useState<ConnectionWire | null>(null);
  const deleting = useDeleteTarget<ConnectionWire>();
  const { reload } = list;
  const statuses = useConnectionStatuses({ kind: SLACK_KIND, initial: initialStatuses, listed: list.items, gone });
  // Another tab's save shows here too.
  const heard = useEffectEvent(() => reload());
  useEffect(() => onSlackConnectionSaved(() => heard()), []);

  function create() {
    setEditing(null);
    drawer.show();
  }

  function edit(connection: ConnectionWire) {
    setEditing(connection);
    drawer.show();
  }

  // Opened from a link to its New or Edit drawer, in a new tab.
  useOpenAsked({ kind: SLACK_CONNECTION_RESOURCE, make: create, listed: connections, edit });

  function gone(connection: ConnectionWire) {
    notify({ title: deletedTitle(connection.name) });
    reload();
  }

  const newButton = (
    <Button size="sm" onClick={create}>
      New connection
    </Button>
  );
  const target = deleting.target?.record;

  return (
    <PageFrame width={PAGE_WIDTH.LIST}>
      <PageHeader title={areaTitle(SLACK_AREA)} actions={newButton} />
      {connections.length === 0 ? (
        <EmptyState title="No Slack connections yet" subtitle="Connect a Slack workspace to send posts to.">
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
                <TableHeader className="hidden md:table-cell">Workspace</TableHeader>
                <TableHeader>Status</TableHeader>
                <TableHeader>
                  <span className="sr-only">Actions</span>
                </TableHeader>
              </TableRow>
            </TableHead>
            <TableBody>
              {connections.map((connection) => {
                const status = statuses.statusOf(connection);
                const workspace = statuses.of(connection.id)?.service_name ?? "";
                return (
                  <TableRow key={connection.id}>
                    <TableCell className="w-full max-w-0">
                      <button
                        type="button"
                        onClick={() => edit(connection)}
                        aria-haspopup="dialog"
                        className="block max-w-full truncate text-left font-medium text-foreground hover:underline"
                      >
                        {connection.name}
                      </button>
                      {/* Below md the workspace folds under the name. */}
                      {workspace && <p className="truncate text-xs text-muted md:hidden">{workspace}</p>}
                    </TableCell>
                    <TableCell className="hidden max-w-xs truncate text-muted md:table-cell">
                      <span title={workspace}>{workspace}</span>
                    </TableCell>
                    <TableCell>
                      <ConnectionStatusCell status={status} />
                    </TableCell>
                    <TableCell className="w-0">
                      <Dropdown>
                        <DropdownButton className={ROW_ICON_BUTTON}>
                          <span className="sr-only">Actions for {connection.name}</span>
                          <EllipsisHorizontalIcon aria-hidden className="size-5" />
                        </DropdownButton>
                        <DropdownMenu className="w-44">
                          <DropdownItem onClick={() => edit(connection)}>Edit</DropdownItem>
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
          <ListFooter shown={connections.length} noun={CONNECTION_NOUN} {...list} />
        </div>
      )}
      {drawer.mounted && (
        <SlackConnectionDrawer
          key={drawer.key}
          connection={editing ?? undefined}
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
      {target && (
        <DeleteInUseDialog
          key={`delete-${deleting.target?.opening}`}
          kind={SLACK_CONNECTION_RESOURCE}
          id={target.id}
          name={target.name}
          open={deleting.open}
          onClose={deleting.close}
          onDeleted={() => reload()}
        />
      )}
    </PageFrame>
  );
}
