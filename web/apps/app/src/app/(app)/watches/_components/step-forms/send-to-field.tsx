"use client";

import { ArrowTopRightOnSquareIcon } from "@heroicons/react/20/solid";
import { webRoutes, webhookActions } from "@magpie/api-utils";
import type { WebhookWire } from "@magpie/schema";
import { Button, FormField, MetaLine, Select, type SelectOption } from "@magpie/ui";

import { onWebhookSaved } from "@/app/_lib/webhook-channel";
import { shownHost } from "@/app/_lib/webhook-target";
import { OutboundLink } from "../../../_components/outbound-link";
import { OWN_URL } from "../../_lib/step-forms";
import { UNREAD, useSavedList, type SavedSource } from "./use-saved-list";

/** The Send to choice that opens New webhook rather than picking one. */
const NEW_WEBHOOK = "new";

/** What Send to is labelled. */
export const SEND_TO = "Send to";

/** Where saved webhooks come from. */
const WEBHOOKS: SavedSource<WebhookWire> = {
  list: webhookActions.list,
  get: webhookActions.get,
  onSaved: onWebhookSaved,
};

/** What Send to says, beside Retry, when the list couldn't be read (the
 * step's own URL and New webhook still work), or when only the step's own
 * saved webhook, past the pages read, couldn't (the list still shows). */
const UNREAD_WORDS = {
  [UNREAD.LIST]: "Couldn't load your saved webhooks.",
  [UNREAD.PICKED]: "Couldn't load the saved webhook this step sends to.",
} as const;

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
  const { saved, unread, retry, openedNew, choseOther } = useSavedList(
    WEBHOOKS,
    value === OWN_URL || !value ? null : value,
    (webhook) => onChange(webhook.id),
  );

  function openNew() {
    openedNew();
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
            choseOther();
            onChange(choice);
          }}
        />
      </FormField>
      {unread && (
        // As a list's failed page reads (ListFooter): what's wrong, and Retry.
        <div className="-mt-4 flex items-center justify-between gap-3 text-xs">
          <p role="alert" className="text-danger">
            {UNREAD_WORDS[unread]}
          </p>
          <Button type="button" variant="outline" size="sm" onClick={retry}>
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
