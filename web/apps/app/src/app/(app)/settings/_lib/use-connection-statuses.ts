"use client";

import { useEffect, useEffectEvent, useRef, useState } from "react";
import { RESULT, connectionActions, isGone } from "@magpie/api-utils";
import type {
  ConnectionKind,
  ConnectionStatusListResponse,
  ConnectionStatusResponse,
  ConnectionWire,
} from "@magpie/schema";
import { STATUS_TONE, useNotification } from "@magpie/ui";

import { CONNECTION_STATUS, connectionStatusOf, type ConnectionStatus } from "@/app/_lib/connection-status";
import { ensureOk, redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";

type Statuses = Map<string, ConnectionStatusResponse>;

function statusesOf(read: ConnectionStatusListResponse): Statuses {
  return new Map((read.items ?? []).map((item) => [item.connection_id, item]));
}

/** A kind's connections' statuses as Settings lists them: read with the page
 * on the server (`initial`, null when that read failed), read again here
 * after the list changes (`listed`), and a row's Check now, said in a
 * notification. A Check now's answer is kept apart from the read, so a read
 * that failed still says so (with Retry) while the checked row shows what
 * Check now found. `gone`: Check now found the connection deleted. */
export function useConnectionStatuses({
  kind,
  initial,
  listed,
  gone,
}: {
  kind: ConnectionKind;
  initial: ConnectionStatusListResponse | null;
  listed: readonly ConnectionWire[] | null;
  gone: (connection: ConnectionWire) => void;
}) {
  const notify = useNotification();
  // Each connection's status as last read (null: the read failed).
  const [read, setRead] = useState<Statuses | null>(() => (initial ? statusesOf(initial) : null));
  // What a Check now found since the last read.
  const [checked, setChecked] = useState<Statuses>(new Map());
  // The connections a Check now is waiting on.
  const [checking, setChecking] = useState<ReadonlySet<string>>(new Set());
  const [retrying, setRetrying] = useState(false);

  async function reread() {
    const res = await connectionActions.statuses(kind);
    if (redirectIfUnauthenticated(res)) return;
    setRead(res.status === RESULT.OK ? statusesOf(res.data) : null);
    if (res.status === RESULT.OK) setChecked(new Map());
  }

  // Read again after the list changes here (the first read came with the page).
  const firstRead = useRef(true);
  const rereadNow = useEffectEvent(() => void reread());
  useEffect(() => {
    if (firstRead.current) {
      firstRead.current = false;
      return;
    }
    rereadNow();
  }, [listed]);

  async function retry() {
    setRetrying(true);
    await reread();
    setRetrying(false);
  }

  async function checkNow(connection: ConnectionWire) {
    if (checking.has(connection.id)) return;
    setChecking((now) => new Set(now).add(connection.id));
    const res = await connectionActions.checkNow(connection.id);
    setChecking((now) => {
      const next = new Set(now);
      next.delete(connection.id);
      return next;
    });
    if (isGone(res)) return gone(connection);
    if (!ensureOk(res, notify, "Couldn't check the connection")) return;
    const status = connectionStatusOf(res.data);
    setChecked((now) => new Map(now).set(connection.id, res.data));
    notify({
      title: `${connection.name}: ${status.label}`,
      body: status.reason ?? undefined,
      isError: status.tone !== STATUS_TONE.POSITIVE,
    });
  }

  /** What a connection's row shows: Check now's answer, else the read's. */
  function of(id: string): ConnectionStatusResponse | undefined {
    return checked.get(id) ?? read?.get(id);
  }

  function statusOf(connection: ConnectionWire): ConnectionStatus {
    if (checking.has(connection.id)) {
      return { label: CONNECTION_STATUS.CHECKING, tone: STATUS_TONE.NEUTRAL, reason: null };
    }
    return connectionStatusOf(of(connection.id));
  }

  return { failed: read === null, retrying, retry, checkNow, of, statusOf };
}
