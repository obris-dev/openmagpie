"use client";

import { useEffect, useEffectEvent, useRef, useState, type ReactNode } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { EllipsisHorizontalIcon } from "@heroicons/react/20/solid";
import { EDIT_PARAM, FAILURE, IMPORT_PARAM, RESULT, openbowerSignalActions, webRoutes } from "@magpie/api-utils";
import type { OpenBowerSignalWire } from "@magpie/schema";
import {
  Button,
  Dropdown,
  DropdownButton,
  DropdownItem,
  DropdownMenu,
  EmptyState,
  Skeleton,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  useNotification,
} from "@magpie/ui";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { ROW_ICON_BUTTON } from "@/app/_lib/icon-button";
import { useDrawer } from "@/app/_lib/use-drawer";
import { useKeysetList } from "@/app/_lib/use-keyset-list";
import { ListFooter } from "../../../_components/list-footer";
import { HEADER_BUTTON_CLASS } from "../../../_components/page-header";
import { DeleteInUseDialog, useDeleteTarget } from "../../_components/delete-in-use-dialog";
import { NO_COLUMNS } from "../_lib/signal-form";
import { SIGNAL_RESOURCE } from "../_lib/signal-resource";
import { NewSignalDrawer } from "./new-signal-drawer";
import { SignalDrawer } from "./signal-drawer";

const NEEDS_CONNECTION_ID = "openbower-new-signal-needs-connection";

/** The account's saved signals on Settings | OpenBower, newest first, each
 * with its columns: a name opens its edit drawer, a row's ⋯ edits or
 * deletes it (it stays in OpenBower). It reads its own first page (a list
 * that can't load says so beside Retry, the page's connection still shown),
 * and again when its tab is shown again (a signal imported from the CLI).
 * Its actions go in the page's header (`header` draws the header around
 * them): Import signal, and New signal, off with its reason beside it
 * until the account is `connected`. The drawers and the delete confirm are
 * this component's. */
export function SavedSignals({
  connected,
  header,
  onConnectionChanged,
}: {
  connected: boolean;
  header: (actions: ReactNode) => ReactNode;
  /** A create found the connection missing or unusable: the page reads it again. */
  onConnectionChanged: () => void;
}) {
  const list = useKeysetList<OpenBowerSignalWire>(null, (after) => openbowerSignalActions.list(after), {
    loadFirst: true,
  });
  const reloadShown = useEffectEvent(() => {
    if (document.visibilityState === "visible") list.reload();
  });
  useEffect(() => {
    const shown = () => reloadShown();
    document.addEventListener("visibilitychange", shown);
    return () => document.removeEventListener("visibilitychange", shown);
  }, []);
  const signals = list.items ?? [];
  const drawer = useDrawer();
  const newDrawer = useDrawer();
  const notify = useNotification();
  const [editing, setEditing] = useState<OpenBowerSignalWire | null>(null);
  const deleting = useDeleteTarget<OpenBowerSignalWire>();

  function importSignal() {
    setEditing(null);
    drawer.show();
  }

  function edit(signal: OpenBowerSignalWire) {
    setEditing(signal);
    drawer.show();
  }

  // Opened to import one or edit one (an OpenBower step's Import signal or
  // Edit in Settings, in a new tab): that drawer opens at once, and the
  // address drops the ask so a reload doesn't repeat it. One to edit that the
  // list hasn't read is read on its own.
  const router = useRouter();
  const params = useSearchParams();
  const askedImport = params.get(IMPORT_PARAM) !== null;
  const askedEdit = params.get(EDIT_PARAM);
  const openedAsked = useRef(false);
  const openAsked = useEffectEvent(async () => {
    router.replace(webRoutes.settingsOpenBower);
    if (askedImport) return importSignal();
    if (!askedEdit) return;
    const listed = signals.find((signal) => signal.id === askedEdit);
    if (listed) return edit(listed);
    const res = await openbowerSignalActions.get(askedEdit);
    if (redirectIfUnauthenticated(res)) return;
    if (res.status === RESULT.OK) return edit(res.data);
    // Gone (deleted since the link was made): the list is all there is to show.
    if (res.reason === FAILURE.MISSING) return;
    notify({ title: "Couldn't open the signal", body: res.message, isError: true });
  });
  useEffect(() => {
    if ((!askedImport && !askedEdit) || openedAsked.current) return;
    openedAsked.current = true;
    void openAsked();
  }, [askedImport, askedEdit]);

  const importButton = (
    // Outline always: New signal is the page's one primary action, on or off.
    <Button size="sm" variant="outline" className={HEADER_BUTTON_CLASS} onClick={importSignal}>
      Import signal
    </Button>
  );
  const newButton = (
    <Button
      size="sm"
      variant="primary"
      className={HEADER_BUTTON_CLASS}
      onClick={newDrawer.show}
      disabled={!connected}
      aria-describedby={connected ? undefined : NEEDS_CONNECTION_ID}
    >
      New signal
    </Button>
  );
  // New signal needs the connection: off until then, its reason right under
  // it, so the reason stays beside it and the header keeps its width.
  const actions = (
    <div className="flex flex-col items-end gap-1">
      <div className="flex items-center gap-2">
        {importButton}
        {newButton}
      </div>
      {!connected && (
        <span id={NEEDS_CONNECTION_ID} className="text-xs text-muted">
          Connect OpenBower to create one
        </span>
      )}
    </div>
  );

  return (
    <>
      {header(actions)}
      {list.items === null && !list.failed && (
        <div className="space-y-3" role="status">
          <span className="sr-only">Loading signals…</span>
          <Skeleton className="h-5 w-full" />
          <Skeleton className="h-5 w-2/3" />
        </div>
      )}
      {/* A first read that failed: said beside Retry, never as an empty list. */}
      {list.items === null && list.failed && <ListFooter shown={0} noun={SIGNAL_RESOURCE.noun} {...list} />}
      {list.items === null ? null : signals.length === 0 ? (
        connected ? (
          // Both of the header's creates, in its order.
          <EmptyState title="No signals yet" subtitle="Create one in OpenBower, or import one by its webhook URL.">
            {importButton}
            {newButton}
          </EmptyState>
        ) : (
          <EmptyState title="No signals yet" subtitle="Import one by its webhook URL.">
            {importButton}
          </EmptyState>
        )
      ) : (
        <div>
          <Table>
            <TableHead>
              <TableRow>
                <TableHeader>Name</TableHeader>
                <TableHeader className="hidden md:table-cell">Columns</TableHeader>
                <TableHeader>
                  <span className="sr-only">Actions</span>
                </TableHeader>
              </TableRow>
            </TableHead>
            <TableBody>
              {signals.map((signal) => {
                const labels = (signal.columns ?? []).map((column) => column.label).join(", ") || NO_COLUMNS;
                return (
                  <TableRow key={signal.id}>
                    <TableCell className="w-full max-w-0 md:w-1/3">
                      {/* The name opens its edit drawer: a saved signal has no page of its own. */}
                      <button
                        type="button"
                        onClick={() => edit(signal)}
                        aria-haspopup="dialog"
                        className="block max-w-full truncate text-left font-medium text-foreground hover:underline"
                      >
                        {signal.name}
                      </button>
                      {/* Below md the Columns column folds into this line, so a
                          phone sees everything a desktop row shows. */}
                      <p className="mt-0.5 truncate text-xs text-muted md:hidden">{labels}</p>
                    </TableCell>
                    <TableCell className="hidden max-w-0 truncate text-muted md:table-cell md:w-2/3">
                      <span title={labels}>{labels}</span>
                    </TableCell>
                    <TableCell className="w-0">
                      <Dropdown>
                        <DropdownButton className={ROW_ICON_BUTTON}>
                          <span className="sr-only">Actions for {signal.name}</span>
                          <EllipsisHorizontalIcon aria-hidden className="size-5" />
                        </DropdownButton>
                        <DropdownMenu className="w-40">
                          <DropdownItem onClick={() => edit(signal)}>Edit</DropdownItem>
                          <DropdownItem onClick={() => deleting.ask(signal)} className="text-danger">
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
          <ListFooter shown={signals.length} noun={SIGNAL_RESOURCE.noun} {...list} />
        </div>
      )}
      {newDrawer.mounted && (
        <NewSignalDrawer
          key={newDrawer.key}
          open={newDrawer.open}
          onClose={newDrawer.close}
          afterLeave={newDrawer.afterLeave}
          onSaved={() => list.reload()}
          onConnectionChanged={onConnectionChanged}
        />
      )}
      {drawer.mounted && (
        <SignalDrawer
          key={drawer.key}
          signal={editing ?? undefined}
          open={drawer.open}
          onClose={drawer.close}
          afterLeave={drawer.afterLeave}
          onSaved={() => list.reload()}
          onGone={() => {
            drawer.close();
            list.reload();
            if (editing) notify({ title: `${editing.name} was deleted` });
          }}
        />
      )}
      {deleting.target && (
        // Checks when it opens: one a step sends to lands on the refusal.
        <DeleteInUseDialog
          key={deleting.target.opening}
          kind={SIGNAL_RESOURCE}
          id={deleting.target.record.id}
          name={deleting.target.record.name}
          open={deleting.open}
          onClose={deleting.close}
          onDeleted={() => list.reload()}
        />
      )}
    </>
  );
}
