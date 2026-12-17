"use client";

import { useEffect, useEffectEvent, useRef, useState } from "react";
import { ArrowTopRightOnSquareIcon } from "@heroicons/react/20/solid";
import { FAILURE, RESULT, webRoutes, webhookActions } from "@magpie/api-utils";
import type { WebhookWire } from "@magpie/schema";
import { Button, FormField, MetaLine, Select, type SelectOption } from "@magpie/ui";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { onWebhookSaved } from "@/app/_lib/webhook-channel";
import { shownHost } from "@/app/_lib/webhook-target";
import { OutboundLink } from "../../../_components/outbound-link";
import { OWN_URL } from "../../_lib/step-forms";
import { NewWebhookPick } from "./send-to-pick";

/** The Send to choice that opens New webhook rather than picking one. */
const NEW_WEBHOOK = "new";

/** How many pages of saved webhooks Send to reads (a page is the list's). */
const MAX_PAGES = 10;

/** What Send to is labelled. */
export const SEND_TO = "Send to";

/** What Send to says, beside Retry, when the list couldn't be read (the
 * step's own URL and New webhook still work), or when only the step's own
 * saved webhook, past the pages read, couldn't (the list still shows). */
const UNREAD = {
  LIST: "Couldn't load your saved webhooks.",
  PICKED: "Couldn't load the saved webhook this step sends to.",
} as const;
type Unread = (typeof UNREAD)[keyof typeof UNREAD];

/** Every saved webhook of the account, newest first (up to `MAX_PAGES`);
 * null when a page of it couldn't be read (a part would hide the rest). */
async function savedWebhooks(): Promise<WebhookWire[] | null> {
  const found: WebhookWire[] = [];
  let after: string | null = null;
  for (let page = 0; page < MAX_PAGES; page++) {
    const res = await webhookActions.list(after);
    if (redirectIfUnauthenticated(res) || res.status !== RESULT.OK) return null;
    found.push(...(res.data.items ?? []));
    after = res.data.next_cursor ?? null;
    if (!after) break;
  }
  return found;
}

/** Where a webhook step sends: one of the account's saved webhooks, or a
 * URL for this step only. New webhook opens Settings | Webhooks in a new tab
 * (the step stays as typed); saving there picks it here (`onWebhookSaved`),
 * and coming back to this tab reads the list again, so one added, renamed or
 * deleted there shows. A saved one shows its host and a way to edit it. */
export function SendToField({
  value,
  onChange,
  error,
  id,
  autoFocus,
}: {
  value: string;
  onChange: (sendTo: string) => void;
  error?: string;
  id: string;
  autoFocus: boolean;
}) {
  const [saved, setSaved] = useState<WebhookWire[]>([]);
  const [unread, setUnread] = useState<Unread | null>(null);
  // Each read's number: only the latest lands, so an earlier one finishing
  // last can't put back an older list.
  const latest = useRef(0);
  // Read the list again (Retry, after a read that failed).
  const reread = useRef<() => void>(() => {});
  // The webhook New webhook created, picked once a read holds it.
  const newPick = useRef(new NewWebhookPick());

  // A list read: shown, and New webhook's pick picked once it's in it.
  // The saved webhook picked now, when the list read doesn't hold it.
  const unlisted = useEffectEvent((found: WebhookWire[]) =>
    value !== OWN_URL && !found.some((webhook) => webhook.id === value) ? value : null,
  );
  const landed = useEffectEvent((found: WebhookWire[] | null, pickedUnread: boolean) => {
    setUnread(found === null ? UNREAD.LIST : pickedUnread ? UNREAD.PICKED : null);
    if (found === null) return;
    setSaved(found);
    const pick = newPick.current.landed(found);
    if (pick) onChange(pick);
  });

  useEffect(() => {
    let live = true;
    async function refresh() {
      const read = ++latest.current;
      let found = await savedWebhooks();
      let pickedUnread = false;
      // The step's own saved webhook, past the pages read: read on its own.
      const missing = found && unlisted(found);
      if (found && missing) {
        const res = await webhookActions.get(missing);
        if (redirectIfUnauthenticated(res)) return;
        if (res.status === RESULT.OK) found = [...found, res.data];
        // Gone: nothing to show for it. Unread: said, with Retry, the list kept.
        else pickedUnread = res.reason !== FAILURE.MISSING;
      }
      if (live && read === latest.current) landed(found, pickedUnread);
    }
    void refresh();
    reread.current = () => void refresh();
    const shown = () => {
      if (document.visibilityState === "visible") void refresh();
    };
    document.addEventListener("visibilitychange", shown);
    const stop = onWebhookSaved(({ id: savedId, created }) => {
      newPick.current.heard(savedId, created);
      void refresh();
    });
    return () => {
      live = false;
      document.removeEventListener("visibilitychange", shown);
      stop();
    };
  }, []);

  function openNew() {
    newPick.current.opened();
    window.open(webRoutes.settingsWebhooksNew, "_blank", "noopener");
  }

  const picked = saved.find((webhook) => webhook.id === value);
  const options: SelectOption<string>[] = [
    ...saved.map((webhook) => ({ value: webhook.id, label: webhook.name, aside: shownHost(webhook.url) })),
    {
      value: NEW_WEBHOOK,
      label: "New webhook",
      description: "Opens Settings in a new tab",
      icon: ArrowTopRightOnSquareIcon,
      // A line between the saved webhooks and the two other ways, when there are any.
      divided: saved.length > 0,
    },
    { value: OWN_URL, label: "A URL for this step only", description: "Not saved in Settings" },
  ];
  return (
    <>
      <FormField label={SEND_TO} htmlFor={id} error={error}>
        <Select
          id={id}
          label={SEND_TO}
          autoFocus={autoFocus}
          value={value}
          options={options}
          // Until its webhook is read, a picked one is named only as that.
          placeholder={value === OWN_URL ? undefined : "Saved webhook"}
          invalid={Boolean(error)}
          onChange={(choice) => {
            if (choice === NEW_WEBHOOK) return openNew();
            newPick.current.choseOther();
            onChange(choice);
          }}
        />
      </FormField>
      {unread && (
        // As a list's failed page reads (ListFooter): what's wrong, and Retry.
        <div className="-mt-4 flex items-center justify-between gap-3 text-xs">
          <p role="alert" className="text-danger">
            {unread}
          </p>
          <Button type="button" variant="outline" size="sm" onClick={() => reread.current()}>
            Retry
          </Button>
        </div>
      )}
      {picked && (
        <MetaLine
          className="-mt-4 text-xs text-muted"
          items={[
            { key: "host", content: <span className="font-mono">{shownHost(picked.url)}</span> },
            {
              key: "edit",
              content: (
                <OutboundLink href={webRoutes.settingsWebhookEdit(picked.id)} className="text-accent">
                  Edit in Settings
                </OutboundLink>
              ),
            },
          ]}
        />
      )}
    </>
  );
}
