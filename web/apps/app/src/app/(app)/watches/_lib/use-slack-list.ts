"use client";

import { RESULT, type ApiResult } from "@magpie/api-utils";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import type { RecipientKind } from "./slack-recipient";
import { listFailureOf, type ListFailure, type ListRead } from "./step-forms/slack-post-to";
import { READ, useRead } from "./use-read";

/** How long a connection's list read is used again (another drawer opened,
 * the connection picked again) before it's read anew: the server throttles
 * these reads per person (`slack_users`: 10 a minute), as each is up to ten
 * calls to Slack. */
export const SLACK_LIST_FRESH_MS = 60_000;

/** Each list's read by kind and connection, kept while it's asked for and
 * after it's answered (a failed one isn't kept). */
const kept = new Map<string, { at: number; read: Promise<ListRead<unknown> | null> }>();

/** One Slack list (`kind`'s) for `connectionId`, nothing while none is
 * picked: a read asked for in the last minute is used again (one still
 * being answered too), unless asked for anew (Retry, Check again, the tab
 * shown again). */
export function useSlackList<T>(
  kind: RecipientKind,
  connectionId: string | null,
  reader: (id: string) => Promise<ApiResult<{ items?: T[]; complete: boolean }>>,
): { read: ListRead<T>; retry: () => void; refresh: () => void } {
  const key = connectionId ? `${kind}:${connectionId}` : null;
  return useRead<{ items: T[]; complete: boolean }, ListFailure>(key, async (again) => {
    if (!connectionId || !key) return null;
    const hit = kept.get(key);
    // Kept by this key, so it's a list of this kind's `T`.
    if (!again && hit && Date.now() - hit.at < SLACK_LIST_FRESH_MS) return (await hit.read) as ListRead<T> | null;
    const read = readList(connectionId, reader);
    kept.set(key, { at: Date.now(), read });
    const answer = await read;
    if (answer?.status !== READ.OK && kept.get(key)?.read === read) kept.delete(key);
    return answer;
  });
}

async function readList<T>(
  connectionId: string,
  reader: (id: string) => Promise<ApiResult<{ items?: T[]; complete: boolean }>>,
): Promise<ListRead<T> | null> {
  const res = await reader(connectionId);
  if (redirectIfUnauthenticated(res)) return null;
  if (res.status === RESULT.ERROR) return { status: READ.ERROR, failure: listFailureOf(res) };
  if (res.status !== RESULT.OK) return null;
  return { status: READ.OK, data: { items: res.data.items ?? [], complete: res.data.complete } };
}
