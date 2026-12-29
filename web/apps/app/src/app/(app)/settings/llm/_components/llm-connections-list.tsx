"use client";

import { useEffect, useEffectEvent, useRef, useState } from "react";
import { EllipsisHorizontalIcon } from "@heroicons/react/20/solid";
import { RESULT, connectionActions, engineActions, isGone } from "@magpie/api-utils";
import type {
  ConnectionListResponse,
  ConnectionStatusResponse,
  ConnectionWire,
  EngineListResponse,
} from "@magpie/schema";
import {
  Button,
  Dropdown,
  DropdownActionItem,
  DropdownButton,
  DropdownItem,
  DropdownMenu,
  EmptyState,
  MetaLine,
  STATUS_TONE,
  StatusDot,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  Tooltip,
  useNotification,
} from "@magpie/ui";

import { ensureOk, redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { deletedTitle } from "@/app/_lib/form-copy";
import { ROW_ICON_BUTTON } from "@/app/_lib/icon-button";
import { announceLlmConnectionSaved, onLlmConnectionSaved } from "@/app/_lib/llm-connection-channel";
import { LLM_CONNECTION_RESOURCE } from "@/app/_lib/resource-kinds";
import { useDrawer } from "@/app/_lib/use-drawer";
import { useKeysetList } from "@/app/_lib/use-keyset-list";
import { ListFooter } from "../../../_components/list-footer";
import { ReadFailed } from "../../../_components/read-failed";
import { PAGE_WIDTH, PageFrame } from "../../../_components/page-frame";
import { PageHeader } from "../../../_components/page-header";
import { DeleteInUseDialog, useDeleteTarget } from "../../_components/delete-in-use-dialog";
import { LLM_AREA, areaTitle } from "../../_lib/settings-areas";
import { useOpenAsked } from "../../_lib/use-open-asked";
import {
  LLM_KIND,
  LLM_STATUS,
  llmDefaultModel,
  llmHost,
  llmStatusOf,
  madeDefaultWrite,
} from "../_lib/llm-connection-form";
import { DefaultDeleteDialog } from "./default-delete-dialog";
import { LlmConnectionDrawer } from "./llm-connection-drawer";

type Statuses = Map<string, ConnectionStatusResponse>;

function statusesOf(engines: EngineListResponse): Statuses {
  // Every item is a connection's (the engines list names no other).
  return new Map((engines.items ?? []).flatMap((item) => (item.connection_id ? [[item.connection_id, item]] : [])));
}

/** Settings | LLM | Connections: the account's LLM connections, newest first
 * (the server's first page, then more by keyset), each with its address, how
 * its last check went (`/v1/engines`, read with the page on the server and
 * again after a change here; it calls no LLM) and its
 * default model. A name opens its Edit drawer; a row's ⋯ edits it, makes it
 * the default, checks it now or deletes it. The default can't be deleted
 * while others are left (its dialog says so); the last can, unless steps on
 * Default still run on it. */
export function LlmConnectionsList({
  initialPage,
  initialEngines,
}: {
  initialPage: ConnectionListResponse;
  /** Null when the server couldn't read the statuses. */
  initialEngines: EngineListResponse | null;
}) {
  const list = useKeysetList<ConnectionWire>(initialPage, (after) => connectionActions.listOfKind(LLM_KIND, after));
  const connections = list.items ?? [];
  const drawer = useDrawer();
  const notify = useNotification();
  const [editing, setEditing] = useState<ConnectionWire | null>(null);
  const deleting = useDeleteTarget<ConnectionWire>();
  // Each connection's status as last checked (null: the read failed).
  const [statuses, setStatuses] = useState<Statuses | null>(() => (initialEngines ? statusesOf(initialEngines) : null));
  // The connections a Check now is waiting on.
  const [checking, setChecking] = useState<ReadonlySet<string>>(new Set());
  const [retrying, setRetrying] = useState(false);

  async function readStatuses() {
    const res = await engineActions.list();
    if (redirectIfUnauthenticated(res)) return;
    setStatuses(res.status === RESULT.OK ? statusesOf(res.data) : null);
  }

  // Read again after the list changes here (the first read came with the page).
  const firstRead = useRef(true);
  const reread = useEffectEvent(() => void readStatuses());
  useEffect(() => {
    if (firstRead.current) {
      firstRead.current = false;
      return;
    }
    reread();
  }, [list.items]);

  async function retryStatuses() {
    setRetrying(true);
    await readStatuses();
    setRetrying(false);
  }

  const { reload } = list;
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

  async function checkNow(connection: ConnectionWire) {
    if (checking.has(connection.id)) return;
    setChecking((now) => new Set(now).add(connection.id));
    const res = await connectionActions.checkNow(connection.id);
    setChecking((now) => {
      const next = new Set(now);
      next.delete(connection.id);
      return next;
    });
    if (isGone(res)) return gone(connection);
    if (!ensureOk(res, notify, "Couldn't check the connection")) return;
    const status = llmStatusOf(res.data);
    setStatuses((now) => new Map(now ?? []).set(connection.id, res.data));
    notify({
      title: `${connection.name}: ${status.label}`,
      body: status.reason ?? undefined,
      isError: status.tone !== STATUS_TONE.POSITIVE,
    });
  }

  function statusOf(connection: ConnectionWire) {
    if (checking.has(connection.id)) return { label: LLM_STATUS.CHECKING, tone: STATUS_TONE.NEUTRAL, reason: null };
    return llmStatusOf(statuses?.get(connection.id));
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
          {statuses === null && (
            <ReadFailed
              words="Couldn't read how each connection's last check went."
              onRetry={() => void retryStatuses()}
              retrying={retrying}
              className="mb-4"
            />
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
                const status = statusOf(connection);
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
                      <Tooltip content={status.reason}>
                        <StatusDot label={status.label} tone={status.tone} />
                        {status.reason && <span className="sr-only">: {status.reason}</span>}
                      </Tooltip>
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
                          <DropdownItem onClick={() => void checkNow(connection)}>Check now</DropdownItem>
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
          reportedModels={(editing && statuses?.get(editing.id)?.available_models) || []}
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
