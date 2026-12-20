"use client";

import { useEffect, useEffectEvent, useId, useState, type ReactNode } from "react";
import { RESULT, isGone, webRoutes } from "@magpie/api-utils";
import type { ResourceUse, ResourceUsedByResponse } from "@magpie/schema";
import { Button, EmptyState, MetaLine, PanelTabs, Skeleton, cn, formatCount } from "@magpie/ui";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { LIST_FRAME } from "@/app/_lib/row-list";
import { SLOW_READ_MS } from "@/app/_lib/slow-read";
import { OutboundLink } from "../../_components/outbound-link";
import { ShowAllToggle } from "../../_components/show-all-toggle";
import type { ResourceKind, UsedByReader } from "@/app/_lib/resource-kind";

/** The watches using `id`, one of `kind` (its Used by), read while `active`:
 * `read` is undefined until the read lands, null when it failed (the server
 * still refuses a delete); `retry` reads them again. One the API says is gone
 * (deleted elsewhere) calls `onGone`, never a Retry that can't work. */
export function useUsedBy(
  kind: ResourceKind,
  id: string | null,
  active: boolean,
  onGone?: () => void,
): { read: ResourceUsedByResponse | null | undefined; retry: () => void } {
  // The read with the id it's for: another id's is never shown as this one's.
  const [held, setHeld] = useState<{ id: string; read: ResourceUsedByResponse | null } | null>(null);
  const [attempt, setAttempt] = useState(0);
  const gone = useEffectEvent(() => onGone?.());
  useEffect(() => {
    if (!id || !active) return;
    let superseded = false;
    async function load() {
      const res = await kind.usedBy(id!);
      if (superseded || redirectIfUnauthenticated(res)) return;
      setHeld({ id: id!, read: res.status === RESULT.OK ? res.data : null });
      if (isGone(res)) gone();
    }
    void load();
    return () => {
      superseded = true;
    };
  }, [kind, id, active, attempt]);
  const retry = () => {
    setHeld(null);
    setAttempt((n) => n + 1);
  };
  return { read: held && held.id === id ? held.read : undefined, retry };
}

/** How many pages of the rest Show all reads (each the server's largest):
 * past that the count says how many are left. */
const REST_PAGES = 10;

/** What Used by says when the rest couldn't be read, beside Show all. */
const REST_UNREAD = "Couldn't load the rest of the watches: Show all tries again.";

/** Every watch past the first page, a page at a time from where `used`
 * ends; null when a page couldn't be read. */
async function restOf(reader: UsedByReader, id: string, used: ResourceUsedByResponse): Promise<ResourceUse[] | null> {
  const found: ResourceUse[] = [];
  let after = used.next_cursor ?? null;
  for (let page = 0; after && page < REST_PAGES; page++) {
    const res = await reader(id, after);
    if (redirectIfUnauthenticated(res) || res.status !== RESULT.OK) return null;
    found.push(...(res.data.watches ?? []));
    after = res.data.next_cursor ?? null;
  }
  return found;
}

/** The Used by of `id`, one of `kind` (a webhook's, a signal's): one row
 * per watch with a step that sends to it, the watch (a link in a new tab, so
 * the drawer or dialog it's in stays as it was) and how many of its steps do
 * when more than one. Past the first page, "Show all N" reads the rest and
 * opens them in place. */
export function UsedByList({ kind, id, used }: { kind: ResourceKind; id: string; used: ResourceUsedByResponse }) {
  const listId = useId();
  const [open, setOpen] = useState(false);
  // The watches past the first page, once read (kept for Show fewer, then all again).
  const [rest, setRest] = useState<ResourceUse[] | null>(null);
  const [reading, setReading] = useState(false);
  const [unread, setUnread] = useState(false);
  const watches = open && rest ? [...(used.watches ?? []), ...rest] : (used.watches ?? []);
  const total = used.watch_count ?? 0;
  const more = total - watches.length;

  async function toggle() {
    if (open) return setOpen(false);
    if (rest) return setOpen(true);
    setReading(true);
    setUnread(false);
    const read = await restOf(kind.usedBy, id, used);
    setReading(false);
    if (read === null) return setUnread(true);
    setRest(read);
    setOpen(true);
  }

  return (
    <ul id={listId} className={cn(LIST_FRAME, "divide-y divide-hairline")}>
      {watches.map((use) => (
        <li key={use.watch_id} className="px-3 py-2">
          <MetaLine
            items={[
              {
                key: "watch",
                content: (
                  <OutboundLink href={webRoutes.watch(use.watch_id)} className="text-accent">
                    {use.watch_name}
                  </OutboundLink>
                ),
              },
              ...(use.step_count > 1
                ? [{ key: "steps", content: <span className="text-muted">{formatCount(use.step_count)} steps</span> }]
                : []),
            ]}
          />
        </li>
      ))}
      {((more > 0 && used.next_cursor) || open) && (
        <li className="flex flex-wrap items-center gap-x-3 gap-y-1 px-3 py-2">
          {open && more > 0 && <span className="text-muted">and {formatCount(more)} more</span>}
          <ShowAllToggle
            open={open}
            total={total}
            label="Used by"
            controls={listId}
            onToggle={() => void toggle()}
            disabled={reading}
          />
          {unread && (
            <span role="alert" className="text-danger">
              {REST_UNREAD}
            </span>
          )}
        </li>
      )}
    </ul>
  );
}

/** A drawer's Used by tab: one row per watch with a step that sends to `id`.
 * While it's read, nothing, then a skeleton past `SLOW_READ_MS` (DESIGN,
 * Loading); what's wrong with Retry if it couldn't be. */
function UsedByPanel({
  kind,
  id,
  used,
  onRetry,
}: {
  kind: ResourceKind;
  id: string;
  used: ResourceUsedByResponse | null | undefined;
  onRetry: () => void;
}) {
  const noun = kind.noun.one;
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    if (used !== undefined) return;
    const timer = setTimeout(() => setSlow(true), SLOW_READ_MS);
    return () => clearTimeout(timer);
  }, [used]);
  if (used === undefined) {
    return slow ? (
      <div className="space-y-2" role="status">
        <span className="sr-only">Reading the watches that use this {noun}…</span>
        <Skeleton className="h-4 w-2/3" />
        <Skeleton className="h-4 w-1/2" />
      </div>
    ) : null;
  }
  if (used === null) {
    return (
      <div className="flex items-center justify-between gap-3 text-sm">
        <p role="alert" className="text-danger">
          Couldn&apos;t load the watches that use this {noun}.
        </p>
        <Button type="button" variant="outline" size="sm" onClick={onRetry}>
          Retry
        </Button>
      </div>
    );
  }
  if (!used.watch_count) return <EmptyState title={`No watch sends to this ${noun}`} />;
  return <UsedByList kind={kind} id={id} used={used} />;
}

/** An edit drawer's tabs: its settings, and the watches that use it. */
const TAB = { SETTINGS: "settings", USED_BY: "used-by" } as const;
type DrawerTab = (typeof TAB)[keyof typeof TAB];

/** An edit drawer's Used by, read while it's `open` (`id` null: a drawer
 * that creates one, nothing to read), and which tab shows. `onSettings` is
 * when the form's own actions (the footer) show: Used by is read only.
 * `onGone`: the record was deleted elsewhere (the drawer closes and says so). */
export function useUsedByTabs(kind: ResourceKind, id: string | null, open: boolean, onGone: () => void) {
  const { read, retry } = useUsedBy(kind, id, open, onGone);
  const [tab, setTab] = useState<DrawerTab>(TAB.SETTINGS);
  return { used: read, retry, tab, setTab, onSettings: tab === TAB.SETTINGS };
}

/** A drawer's body for a record with a Used by (DESIGN.md, "A drawer with
 * something to show beside its form"): an edit (`id`) gets tabs, Settings
 * holding `form` and "Used by N"; a drawer that creates one is just `form`
 * (nothing uses it yet). Switching is held while `busy` (a save or a check
 * is out: its answer shows on Settings). */
export function UsedByTabs({
  kind,
  id,
  label,
  form,
  busy,
  tabs,
}: {
  kind: ResourceKind;
  id: string | null;
  label: string;
  form: ReactNode;
  busy: boolean;
  tabs: ReturnType<typeof useUsedByTabs>;
}) {
  if (!id) return form;
  const { used, retry, tab, setTab } = tabs;
  return (
    <PanelTabs
      label={label}
      selected={tab}
      onChange={(key) => setTab(key as DrawerTab)}
      disabled={busy}
      tabs={[
        { key: TAB.SETTINGS, label: "Settings", panel: form },
        {
          key: TAB.USED_BY,
          label: "Used by",
          // Watches, as the tab's rows are (an older server sends no count: the rows it named).
          count: used ? (used.watch_count ?? 0) : undefined,
          panel: <UsedByPanel kind={kind} id={id} used={used} onRetry={retry} />,
        },
      ]}
    />
  );
}
