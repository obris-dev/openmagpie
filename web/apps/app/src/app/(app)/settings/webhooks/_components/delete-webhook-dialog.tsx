"use client";

import { useEffect, useState } from "react";
import { RESULT, webhookActions } from "@magpie/api-utils";
import { WebhookInUseResponseSchema, type WebhookUsedByResponse, type WebhookWire } from "@magpie/schema";
import { Button, DeleteQuestion, Dialog, Skeleton, formatCount, useNotification } from "@magpie/ui";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { SLOW_READ_MS } from "@/app/_lib/slow-read";
import { UsedByList, useUsedBy } from "./used-by";

// The refusal's code, from the contract (its `error` literal).
const WEBHOOK_IN_USE = WebhookInUseResponseSchema.shape.error.unwrap().value;

/** Delete a saved webhook after a yes or no. One a step sends to can't be
 * deleted: the dialog says so with the steps to change, read when it opens
 * (and from a refusal, should a step have picked it since). */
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
  const { read } = useUsedBy(webhook.id, open);
  const [refused, setRefused] = useState<WebhookUsedByResponse | null>(null);
  const used = refused ?? (read && (read.watch_count ?? 0) > 0 ? read : null);
  // The read has taken long enough that the dialog opens without it (DESIGN.md:
  // straight on the answer when it's quick, else a skeleton with only Cancel).
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    if (!open) return;
    const timer = setTimeout(() => setSlow(true), SLOW_READ_MS);
    return () => clearTimeout(timer);
  }, [open]);

  async function remove() {
    setBusy(true);
    const res = await webhookActions.remove(webhook.id);
    setBusy(false);
    if (redirectIfUnauthenticated(res)) return;
    if (res.status === RESULT.OK) {
      notify({ title: `Deleted ${webhook.name}` });
      onClose();
      onDeleted();
      return;
    }
    const refusal = res.code === WEBHOOK_IN_USE ? WebhookInUseResponseSchema.safeParse(res.body) : null;
    if (refusal?.success) {
      // A refusal means at least one watch, whatever an older API's body says.
      const watches = refusal.data.watches ?? [];
      setRefused({ ...refusal.data, watches, watch_count: Math.max(refusal.data.watch_count ?? 0, watches.length, 1) });
      return;
    }
    notify({ title: "Couldn't delete the webhook", body: res.message, isError: true });
  }

  const close = busy ? () => {} : onClose;
  // The watches it's used in.
  const watches = used?.watch_count ?? 0;
  const shown = open && (read !== undefined || refused !== null || slow);
  // One Dialog throughout, so the confirm and "in use" change in place.
  return (
    <Dialog
      open={shown}
      onClose={close}
      title={used ? "This webhook is in use" : "Delete webhook"}
      footer={
        used ? (
          <Button variant="outline" onClick={onClose}>
            Close
          </Button>
        ) : (
          <>
            <Button variant="outline" onClick={onClose} disabled={busy}>
              Cancel
            </Button>
            {/* Only once the read is in: while it loads the answer may still be
                "in use", which has no Delete. */}
            {read !== undefined && (
              <Button variant="danger" loading={busy} onClick={() => void remove()}>
                {busy ? "Deleting…" : "Delete"}
              </Button>
            )}
          </>
        )
      }
    >
      {read === undefined && !refused ? (
        <div className="space-y-2 py-0.5" role="status">
          <span className="sr-only">Checking whether steps use this webhook…</span>
          <Skeleton className="h-4 w-full" />
          <Skeleton className="h-4 w-1/2" />
        </div>
      ) : used ? (
        <div className="space-y-3">
          <p>
            <strong className="font-semibold">{webhook.name}</strong> is used in{" "}
            {watches === 1 ? "a watch" : `${formatCount(watches)} watches`}. Point the steps that send to it at another
            webhook or a URL of their own, then delete this webhook.
          </p>
          <UsedByList webhookId={webhook.id} used={used} />
        </div>
      ) : (
        <DeleteQuestion name={webhook.name} />
      )}
    </Dialog>
  );
}
