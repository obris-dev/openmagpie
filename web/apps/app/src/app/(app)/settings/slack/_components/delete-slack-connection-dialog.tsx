"use client";

import { useState } from "react";
import { RESULT, connectionActions, isGone } from "@magpie/api-utils";
import type { ConnectionWire } from "@magpie/schema";
import { DeleteDialog, useNotification } from "@magpie/ui";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { deletedTitle } from "@/app/_lib/form-copy";

/** Delete a Slack connection, after a yes or no. One deleted meanwhile (another
 * tab) is the same outcome. */
export function DeleteSlackConnectionDialog({
  connection,
  open,
  onClose,
  onDeleted,
}: {
  connection: ConnectionWire;
  open: boolean;
  onClose: () => void;
  onDeleted: () => void;
}) {
  const notify = useNotification();
  const [busy, setBusy] = useState(false);

  async function remove() {
    setBusy(true);
    const res = await connectionActions.remove(connection.id);
    setBusy(false);
    if (redirectIfUnauthenticated(res)) return;
    if (res.status !== RESULT.OK && !isGone(res)) {
      notify({ title: "Couldn't delete the connection", body: res.message, isError: true });
      return;
    }
    notify({ title: deletedTitle(connection.name) });
    onClose();
    onDeleted();
  }

  return (
    <DeleteDialog
      open={open}
      onClose={onClose}
      noun="connection"
      name={connection.name}
      outcome="The Slack app stays in the workspace; remove it in Slack if you no longer need it."
      busy={busy}
      onConfirm={() => void remove()}
    />
  );
}
