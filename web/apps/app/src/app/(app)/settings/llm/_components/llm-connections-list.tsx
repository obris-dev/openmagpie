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
  useNotification,
} from "@magpie/ui";

import { ensureOk } from "@/app/_lib/ensure-ok";
import { deletedTitle } from "@/app/_lib/form-copy";
import { ROW_ICON_BUTTON } from "@/app/_lib/icon-button";
import { announceLlmConnectionSaved, onLlmConnectionSaved } from "@/app/_lib/llm-connection-channel";
import { LLM_CONNECTION_RESOURCE } from "@/app/_lib/resource-kinds";
import { useDrawer } from "@/app/_lib/use-drawer";
import { useKeysetList } from "@/app/_lib/use-keyset-list";
import { ListFooter } from "../../../_components/list-footer";
import { PAGE_WIDTH, PageFrame } from "../../../_components/page-frame";
import { PageHeader } from "../../../_components/page-header";
import { ConnectionStatusCell, StatusesReadFailed } from "../../_components/connection-status-cell";
import { DeleteInUseDialog, useDeleteTarget } from "../../_components/delete-in-use-dialog";
import { LLM_AREA, areaTitle } from "../../_lib/settings-areas";
import { useConnectionStatuses } from "../../_lib/use-connection-statuses";
import { useOpenAsked } from "../../_lib/use-open-asked";
import {
  LLM_KIND,
  llmDefaultModel,
  llmHost,
  madeDefaultWrite,
} from "../_lib/llm-connection-form";
import { DefaultDeleteDialog } from "./default-delete-dialog";
import { LlmConnectionDrawer } from "./llm-connection-drawer";

/** Settings | LLM | Connections: the account's LLM connections, newest first
 * (the server's first page, then more by keyset), each with its address, how
 * its last check went (`/v1/connections/statuses`, read with the page on the
 * server and again after a change here; it calls no LLM) and its
 * default model. A name opens its Edit drawer; a row's ⋯ edits it, makes it
 * the default, checks it now or deletes it. The default can't be deleted
 * while others are left (its dialog says so); the last can, unless steps on
 * Default still run on it. */
export function LlmConnectionsList({
  initialPage,
  initialStatuses,
}: {
  initialPage: ConnectionListResponse;
  /** Null when the server couldn't read the statuses. */
  initialStatuses: ConnectionStatusListResponse | null;
}) {
  const list = useKeysetList<ConnectionWire>(initialPage, (after) => connectionActions.listOfKind(LLM_KIND, after));
  const connections = list.items ?? [];
  const drawer = useDrawer();
  const notify = useNotification();
  const [editing, setEditing] = useState<ConnectionWire | null>(null);
  const deleting = useDeleteTarget<ConnectionWire>();
  const { reload } = list;
  const statuses = useConnectionStatuses({ kind: LLM_KIND, initial: initialStatuses, listed: list.items, gone });
  // Another tab's save (a step's Add a connection) shows here too.
  const heard = useEffectEvent(() => reload());
  useEffect(() => onLlmConnectionSaved(() => heard()), []);

  function create() {
    setEditing(null);
    drawer.show();
  }

  function edit(connection: ConnectionWire) {
    setEditing(connection);
    drawer.show();
  }

  // Opened from a step's Add a connection or Edit in Settings, in a new tab.
  useOpenAsked({ kind: LLM_CONNECTION_RESOURCE, make: create, listed: connections, edit });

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
    const res = await connectionActions.update(connection.id, madeDefaultWrite(read.data));
    if (isGone(res)) return gone(connection);
    if (!ensureOk(res, notify, failed)) return;
    announceLlmConnectionSaved({ id: connection.id, created: false });
    reload();
  }

  const newButton = (
    <Button size="sm" onClick={create}>
      New connection
    </Button>
  );
  const others = connections.length > 1;
  const target = deleting.target?.record;

  return (
    <PageFrame width={PAGE_WIDTH.LIST}>
      <PageHeader title={areaTitle(LLM_AREA)} actions={newButton} />
      {connections.length === 0 ? (
        <EmptyState
          title="No LLM connections yet"
          subtitle="Add the OpenAI-compatible LLM your filter and extract steps use."
        >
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
                <TableHeader className="hidden md:table-cell">Address</TableHeader>
                <TableHeader>Status</TableHeader>
                <TableHeader className="hidden md:table-cell">Default model</TableHeader>
                <TableHeader>
                  <span className="sr-only">Actions</span>
                </TableHeader>
              </TableRow>
            </TableHead>
            <TableBody>
              {connections.map((connection) => {
                const status = statuses.statusOf(connection);
                const host = llmHost(connection);
                const model = llmDefaultModel(connection);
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
                        {connection.is_default && (
                          <span className="shrink-0 rounded-sm border border-hairline px-1.5 text-xs text-muted">
                            Default
                          </span>
                        )}
                      </span>
                      {/* Below md the address and default model fold under the name. */}
                      <MetaLine
                        className="truncate text-xs text-muted md:hidden"
                        items={[
                          { key: "host", content: host },
                          { key: "model", content: model },
                        ].filter((item) => item.content)}
                      />
                    </TableCell>
                    <TableCell className="hidden max-w-xs truncate font-mono text-[13px] text-muted md:table-cell">
                      <span title={host}>{host}</span>
                    </TableCell>
                    <TableCell>
                      <ConnectionStatusCell status={status} />
                    </TableCell>
                    <TableCell className="hidden max-w-48 truncate text-muted md:table-cell">
                      <span title={model}>{model}</span>
                    </TableCell>
                    <TableCell className="w-0">
                      <Dropdown>
                        <DropdownButton className={ROW_ICON_BUTTON}>
                          <span className="sr-only">Actions for {connection.name}</span>
                          <EllipsisHorizontalIcon aria-hidden className="size-5" />
                        </DropdownButton>
                        <DropdownMenu className="w-44">
                          <DropdownItem onClick={() => edit(connection)}>Edit</DropdownItem>
                          <DropdownActionItem
                            action={{
                              label: "Make default",
                              off: connection.is_default ? "Already the default" : undefined,
                              onSelect: () => void makeDefault(connection),
                            }}
                          />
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
          <ListFooter shown={connections.length} noun={LLM_CONNECTION_RESOURCE.noun} {...list} />
        </div>
      )}
      {drawer.mounted && (
        <LlmConnectionDrawer
          key={drawer.key}
          connection={editing ?? undefined}
          reportedModels={(editing && statuses.of(editing.id)?.available_models) || []}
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
      {target && target.is_default && others ? (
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
            kind={LLM_CONNECTION_RESOURCE}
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
