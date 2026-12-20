"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { RESULT, watchActions, webRoutes } from "@magpie/api-utils";
import type { WatchWire } from "@magpie/schema";
import { DeleteDialog, useNotification } from "@magpie/ui";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { deletedTitle } from "@/app/_lib/form-copy";

/** Delete a watch, after a yes or no (`DeleteDialog`). */
export function DeleteWatchDialog({
  watch,
  open,
  onClose,
  onDeleted,
}: {
  watch: WatchWire;
  open: boolean;
  onClose: () => void;
  /** After the delete; by default, back to the Watches list. */
  onDeleted?: () => void;
}) {
  const router = useRouter();
  const notify = useNotification();
  const [busy, setBusy] = useState(false);

  async function remove() {
    setBusy(true);
    const res = await watchActions.remove(watch.id);
    setBusy(false);
    if (redirectIfUnauthenticated(res)) return;
    if (res.status !== RESULT.OK) {
      notify({ title: "Couldn't delete the watch", body: res.message, isError: true });
      return;
    }
    notify({ title: deletedTitle(watch.name) });
    if (onDeleted) {
      onClose();
      onDeleted();
    } else router.push(webRoutes.watches);
  }

  return (
    <DeleteDialog
      open={open}
      onClose={onClose}
      noun="watch"
      name={watch.name}
      busy={busy}
      onConfirm={() => void remove()}
    />
  );
}
