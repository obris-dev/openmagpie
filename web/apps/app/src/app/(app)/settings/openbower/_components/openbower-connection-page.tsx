"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { FAILURE, RESULT, connectionActions } from "@magpie/api-utils";
import type { ConnectionWire } from "@magpie/schema";
import { ConfirmDialog, MetaLine, STATUS_TONE, StatusDot, cn, useNotification } from "@magpie/ui";

import { announceConnectionChanged, onConnectionChanged } from "@/app/_lib/connection-channel";
import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { TOUCH_TARGET } from "@/app/_lib/touch";
import { useDrawer } from "@/app/_lib/use-drawer";
import { PAGE_WIDTH, PageFrame } from "../../../_components/page-frame";
import { PageHeader } from "../../../_components/page-header";
import { OPENBOWER_AREA } from "../../_lib/settings-areas";
import { OPENBOWER_KIND, STALE_SAID, connectionHost, type Stale } from "../_lib/connection-form";
import { ConnectionDrawer } from "./connection-drawer";
import { SavedSignals } from "./saved-signals";

/** Settings | OpenBower: the account's OpenBower connection, said in the
 * status line under the title ("Not connected | Connect" / "Connected |
 * <host> | Manage"), whose action opens the Connect or Manage drawer on the
 * connection as it was then; and its saved signals below (`SavedSignals`,
 * Import signal and New signal in the header). The page reads it again from the server after a
 * save or a disconnect here, when another tab says it changed, and when its
 * tab is shown again (a change from the CLI or another browser). */
export function OpenBowerConnectionPage({ connection }: { connection: ConnectionWire | null }) {
  const router = useRouter();
  const drawer = useDrawer();
  const notify = useNotification();
  const [disconnecting, setDisconnecting] = useState(false);
  const [confirming, setConfirming] = useState(false);
  // The connection the drawer opened on: a read landing while it's open (or
  // sliding out) changes the status line, never the form under the person.
  const [opened, setOpened] = useState<ConnectionWire | null>(null);

  useEffect(() => {
    const reread = () => router.refresh();
    const shown = () => {
      if (document.visibilityState === "visible") reread();
    };
    document.addEventListener("visibilitychange", shown);
    const stop = onConnectionChanged(reread);
    return () => {
      document.removeEventListener("visibilitychange", shown);
      stop();
    };
  }, [router]);

  function open() {
    setOpened(connection);
    drawer.show();
  }

  /** A save or a check found the page out of date: read it again and say
   * what happened (a change made elsewhere, so the status line alone would
   * change without a word). */
  function stale(what: Stale) {
    drawer.close();
    router.refresh();
    notify({ title: STALE_SAID[what] });
  }

  const action = (
    <button type="button" aria-haspopup="dialog" onClick={open} className={cn(TOUCH_TARGET, "text-accent hover:underline")}>
      {connection ? "Manage" : "Connect"}
    </button>
  );
  const host = connection ? connectionHost(connection) : "";
  const status = (
    <MetaLine
      className="text-sm text-muted"
      items={[
        {
          key: "state",
          content: connection ? (
            <StatusDot label="Connected" tone={STATUS_TONE.POSITIVE} />
          ) : (
            <StatusDot label="Not connected" tone={STATUS_TONE.NEUTRAL} />
          ),
        },
        ...(host ? [{ key: "host", content: <span className="font-mono">{host}</span> }] : []),
        { key: "action", content: action },
      ]}
    />
  );

  async function disconnect() {
    if (!connection) return;
    setDisconnecting(true);
    const res = await connectionActions.remove(connection.id);
    setDisconnecting(false);
    if (redirectIfUnauthenticated(res)) return;
    // Gone already (another tab) is the same outcome.
    if (res.status !== RESULT.OK && res.reason !== FAILURE.MISSING) {
      notify({ title: "Couldn't disconnect OpenBower", body: res.message, isError: true });
      return;
    }
    setConfirming(false);
    announceConnectionChanged({ kind: OPENBOWER_KIND });
    router.refresh();
  }

  return (
    <PageFrame width={PAGE_WIDTH.LIST}>
      <SavedSignals
        connected={connection !== null}
        onConnectionChanged={() => router.refresh()}
        header={(actions) => <PageHeader title={OPENBOWER_AREA.name} description={status} actions={actions} />}
      />
      {drawer.mounted && (
        <ConnectionDrawer
          key={drawer.key}
          open={drawer.open}
          onClose={drawer.close}
          afterLeave={drawer.afterLeave}
          connection={opened}
          onSaved={() => router.refresh()}
          onStale={stale}
          onDisconnect={() => {
            drawer.close();
            setConfirming(true);
          }}
        />
      )}
      <ConfirmDialog
        open={confirming}
        onClose={() => setConfirming(false)}
        title="Disconnect OpenBower"
        confirmLabel="Disconnect"
        busyLabel="Disconnecting…"
        busy={disconnecting}
        onConfirm={() => void disconnect()}
      >
        The API key saved here for OpenBower is deleted. It still works in OpenBower.
      </ConfirmDialog>
    </PageFrame>
  );
}
