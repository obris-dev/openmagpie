"use client";

import { useEffect, useEffectEvent, useState, type ReactNode } from "react";
import { EllipsisHorizontalIcon } from "@heroicons/react/20/solid";
import { FAILURE, RESULT, openbowerSignalActions } from "@magpie/api-utils";
import type { OpenBowerSignalWire } from "@magpie/schema";
import {
  Button,
  DeleteDialog,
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
import { NO_COLUMNS } from "../_lib/signal-form";
import { SignalDrawer } from "./signal-drawer";

const SIGNAL_NOUN = { one: "signal", many: "signals" };

/** The account's saved signals on Settings | OpenBower, newest first, each
 * with its columns: a name opens its edit drawer, a row's ⋯ edits or
 * deletes it (it stays in OpenBower). It reads its own first page (a list
 * that can't load says so beside Retry, the page's connection still shown),
 * and again when its tab is shown again (a signal imported from the CLI).
 * Its Import signal goes in the page's header (`header` draws the header
 * around it); the drawer and the delete confirm are this component's. */
export function SavedSignals({ header }: { header: (importButton: ReactNode) => ReactNode }) {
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
  const notify = useNotification();
  const [editing, setEditing] = useState<OpenBowerSignalWire | null>(null);
  const [deleting, setDeleting] = useState<OpenBowerSignalWire | null>(null);
  // The one the confirm names: kept while it fades out, so it never goes blank.
  const [named, setNamed] = useState<OpenBowerSignalWire | null>(null);
  if (deleting && deleting !== named) setNamed(deleting);
  const [removing, setRemoving] = useState(false);

  function importSignal() {
    setEditing(null);
    drawer.show();
  }

  function edit(signal: OpenBowerSignalWire) {
    setEditing(signal);
    drawer.show();
  }

  async function remove() {
    if (!deleting) return;
    setRemoving(true);
    const res = await openbowerSignalActions.remove(deleting.id);
    setRemoving(false);
    if (redirectIfUnauthenticated(res)) return;
    // Gone already (another tab) is the same outcome.
    if (res.status !== RESULT.OK && res.reason !== FAILURE.MISSING) {
      notify({
        title: "Couldn't delete the signal",
        body: res.message,
        isError: true,
      });
      return;
    }
    notify({ title: `Deleted ${deleting.name}` });
    setDeleting(null);
    list.reload();
  }

  const importButton = (
    <Button size="sm" onClick={importSignal}>
      Import signal
    </Button>
  );

  return (
    <>
      {header(importButton)}
      {list.items === null && !list.failed && (
        <div className="space-y-3" role="status">
          <span className="sr-only">Loading signals…</span>
          <Skeleton className="h-5 w-full" />
          <Skeleton className="h-5 w-2/3" />
        </div>
      )}
      {/* A first read that failed: said beside Retry, never as an empty list. */}
      {list.items === null && list.failed && <ListFooter shown={0} noun={SIGNAL_NOUN} {...list} />}
      {list.items === null ? null : signals.length === 0 ? (
        <EmptyState title="No signals yet" subtitle="Import one by its webhook URL.">
          {importButton}
        </EmptyState>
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
                          <DropdownItem onClick={() => setDeleting(signal)} className="text-danger">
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
          <ListFooter shown={signals.length} noun={SIGNAL_NOUN} {...list} />
        </div>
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
      <DeleteDialog
        open={deleting !== null}
        onClose={() => setDeleting(null)}
        noun="signal"
        name={named?.name ?? ""}
        outcome="The signal stays in OpenBower; only the copy saved here is deleted."
        busy={removing}
        onConfirm={() => void remove()}
      />
    </>
  );
}
