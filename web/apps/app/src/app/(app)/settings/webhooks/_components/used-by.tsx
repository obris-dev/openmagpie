"use client";

import { useEffect, useId, useState } from "react";
import { RESULT, webRoutes, webhookActions } from "@magpie/api-utils";
import type { WebhookUse, WebhookUsedByResponse } from "@magpie/schema";
import { MetaLine, cn, formatCount } from "@magpie/ui";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { LIST_FRAME } from "@/app/_lib/row-list";
import { OutboundLink } from "../../../_components/outbound-link";
import { ShowAllToggle } from "../../../_components/show-all-toggle";

/** The watches using saved webhook `id` (its Used by), read while `active`:
 * `read` is undefined until the read lands, null when it failed (the server
 * still refuses a delete); `retry` reads them again. */
export function useUsedBy(
  id: string | null,
  active: boolean,
): { read: WebhookUsedByResponse | null | undefined; retry: () => void } {
  const [read, setRead] = useState<WebhookUsedByResponse | null | undefined>(undefined);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (!id || !active) return;
    let superseded = false;
    async function load() {
      const res = await webhookActions.usedBy(id!);
      if (superseded || redirectIfUnauthenticated(res)) return;
      setRead(res.status === RESULT.OK ? res.data : null);
    }
    void load();
    return () => {
      superseded = true;
    };
  }, [id, active, attempt]);
  const retry = () => {
    setRead(undefined);
    setAttempt((n) => n + 1);
  };
  return { read, retry };
}

/** How many pages of the rest Show all reads (each the server's largest):
 * past that the count says how many are left. */
const REST_PAGES = 10;

/** What Used by says when the rest couldn't be read, beside Show all. */
const REST_UNREAD = "Couldn't load the rest of the watches: Show all tries again.";

/** Every watch past the first page, a page at a time from where `used`
 * ends; null when a page couldn't be read. */
async function restOf(id: string, used: WebhookUsedByResponse): Promise<WebhookUse[] | null> {
  const found: WebhookUse[] = [];
  let after = used.next_cursor ?? null;
  for (let page = 0; after && page < REST_PAGES; page++) {
    const res = await webhookActions.usedBy(id, after);
    if (redirectIfUnauthenticated(res) || res.status !== RESULT.OK) return null;
    found.push(...(res.data.watches ?? []));
    after = res.data.next_cursor ?? null;
  }
  return found;
}

/** A saved webhook's Used by: one row per watch with a step that sends to
 * it, the watch (a link in a new tab, so the drawer or dialog it's in stays
 * as it was) and how many of its steps do when more than one. Past the
 * first page, "Show all N" reads the rest and opens them in place. */
export function UsedByList({ webhookId, used }: { webhookId: string; used: WebhookUsedByResponse }) {
  const listId = useId();
  const [open, setOpen] = useState(false);
  // The watches past the first page, once read (kept for Show fewer, then all again).
  const [rest, setRest] = useState<WebhookUse[] | null>(null);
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
    const read = await restOf(webhookId, used);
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
