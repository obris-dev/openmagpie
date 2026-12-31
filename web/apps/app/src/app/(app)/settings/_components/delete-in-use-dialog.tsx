"use client";

import { useEffect, useState } from "react";
import { RESULT, isGone } from "@magpie/api-utils";
import { ResourceUsedByResponseSchema, type ResourceUsedByResponse } from "@magpie/schema";
import { Button, DeleteQuestion, Dialog, Skeleton, formatCount, useNotification } from "@magpie/ui";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { SLOW_READ_MS } from "@/app/_lib/slow-read";
import type { ResourceKind } from "@/app/_lib/resource-kind";
import { ReadFailed } from "../../_components/read-failed";
import { UsedByList, useUsedBy } from "./used-by";
import { deletedTitle } from "@/app/_lib/form-copy";

/** Which record a list's in-use delete is for. `ask` opens the dialog on one;
 * the record stays named while the dialog fades out (never blank on the way
 * out), and each opening is its own dialog (`opening`, its key), so it starts
 * fresh: its read, its refusal. */
export function useDeleteTarget<T extends { id: string; name: string }>() {
  const [open, setOpen] = useState(false);
  const [target, setTarget] = useState<{ record: T; opening: number } | null>(null);
  return {
    target,
    open,
    ask: (record: T) => {
      setTarget((now) => ({ record, opening: (now?.opening ?? 0) + 1 }));
      setOpen(true);
    },
    close: () => setOpen(false),
  };
}

/** Delete `id` (`name`), one of `kind` (a webhook, a signal, an LLM or a
 * Slack connection), after a yes or no. One a step uses can't be deleted: the dialog says so with the
 * steps to change, read when it opens (a failed read says so, with Retry,
 * above the question: Delete still sends, and the server refuses one in use)
 * (and from a refusal, coded the kind's
 * `inUseCode`, should a step have picked it since). Another coded refusal
 * (the default LLM connection while others are left) lands on the server's
 * words, with Close. The question says what
 * happens (the kind's `outcome`). One deleted meanwhile (another tab) is the
 * same outcome: said as deleted, and the list reads again. */
export function DeleteInUseDialog({
  kind,
  id,
  name,
  open,
  onClose,
  onDeleted,
  last = false,
}: {
  kind: ResourceKind;
  id: string;
  name: string;
  open: boolean;
  onClose: () => void;
  onDeleted: () => void;
  /** The account's last of its kind: an in-use refusal asks what the
   * kind's `lastInUseFix` says (steps that name none run on it too). */
  last?: boolean;
}) {
  const inUseFix = (last && kind.lastInUseFix) || kind.inUseFix;
  const noun = kind.noun.one;
  const notify = useNotification();
  const [busy, setBusy] = useState(false);
  const { read, retry } = useUsedBy(kind, id, open);
  const [refused, setRefused] = useState<ResourceUsedByResponse | null>(null);
  // A refusal for another reason, in the server's words.
  const [refusedWords, setRefusedWords] = useState<string | null>(null);
  const used = refused ?? (read && (read.watch_count ?? 0) > 0 ? read : null);
  // The read has taken long enough that the dialog opens without it (DESIGN.md:
  // straight on the answer when it's quick, else a skeleton with only Cancel).
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    if (!open) return;
    const timer = setTimeout(() => setSlow(true), SLOW_READ_MS);
    return () => clearTimeout(timer);
  }, [open]);

  async function confirm() {
    setBusy(true);
    const res = await kind.remove(id);
    setBusy(false);
    if (redirectIfUnauthenticated(res)) return;
    if (res.status === RESULT.OK || isGone(res)) {
      notify({ title: deletedTitle(name) });
      onClose();
      onDeleted();
      return;
    }
    const refusal = res.code === kind.inUseCode ? ResourceUsedByResponseSchema.safeParse(res.body) : null;
    if (refusal?.success) {
      // A refusal means at least one watch, whatever an older API's body says.
      const watches = refusal.data.watches ?? [];
      setRefused({ ...refusal.data, watches, watch_count: Math.max(refusal.data.watch_count ?? 0, watches.length, 1) });
      return;
    }
    if (res.code) {
      setRefusedWords(res.message);
      return;
    }
    notify({ title: `Couldn't delete the ${noun}`, body: res.message, isError: true });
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
      title={used ? `This ${noun} is in use` : refusedWords ? `Can't delete this ${noun}` : `Delete ${noun}`}
      footer={
        used || refusedWords ? (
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
              <Button variant="danger" loading={busy} onClick={() => void confirm()}>
                {busy ? "Deleting…" : "Delete"}
              </Button>
            )}
          </>
        )
      }
    >
      {/* As ConfirmDialog's body: a dialog's words are 14px. */}
      <div className="text-sm text-foreground">
        {read === undefined && !refused ? (
          <div className="space-y-2 py-0.5" role="status">
            <span className="sr-only">Checking whether steps use this {noun}…</span>
            <Skeleton className="h-4 w-full" />
            <Skeleton className="h-4 w-1/2" />
          </div>
        ) : refusedWords ? (
          <p>{refusedWords}</p>
        ) : used ? (
          <div className="space-y-3">
            <p>
              <strong className="font-semibold">{name}</strong> is used in{" "}
              {watches === 1 ? "a watch" : `${formatCount(watches)} watches`}. {inUseFix}, then delete this {noun}.
            </p>
            <UsedByList kind={kind} id={id} used={used} />
          </div>
        ) : (
          <div className="space-y-3">
            {read === null && <ReadFailed words={`Couldn't check whether steps use this ${noun}.`} onRetry={retry} />}
            <DeleteQuestion name={name} outcome={kind.outcome} />
          </div>
        )}
      </div>
    </Dialog>
  );
}
