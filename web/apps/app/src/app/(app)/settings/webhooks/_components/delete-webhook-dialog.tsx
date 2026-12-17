"use client";

import { useState } from "react";
import { webhookActions } from "@magpie/api-utils";
import type { WebhookWire } from "@magpie/schema";
import { DeleteDialog, useNotification } from "@magpie/ui";

import { ensureOk } from "@/app/_lib/ensure-ok";

/** Delete a saved webhook after a yes or no (the shared `DeleteDialog`). */
export function DeleteWebhookDialog({
  webhook,
  open,
  onClose,
  onDeleted,
}: {
  webhook: WebhookWire;
  open: boolean;
  onClose: () => void;
  onDeleted: () => void;
}) {
  const notify = useNotification();
  const [busy, setBusy] = useState(false);

  async function remove() {
    setBusy(true);
    const res = await webhookActions.remove(webhook.id);
    setBusy(false);
    if (!ensureOk(res, notify, "Couldn't delete the webhook")) return;
    notify({ title: `Deleted ${webhook.name}` });
    onClose();
    onDeleted();
  }

  return (
    <DeleteDialog open={open} onClose={onClose} noun="webhook" name={webhook.name} busy={busy} onConfirm={() => void remove()} />
  );
}
