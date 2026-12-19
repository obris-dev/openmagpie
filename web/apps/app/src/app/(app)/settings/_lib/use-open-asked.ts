"use client";

import { useEffect, useEffectEvent, useRef } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { EDIT_PARAM, RESULT, isGone, type ApiResult } from "@magpie/api-utils";
import { useNotification } from "@magpie/ui";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";

/** A Settings list opened from a link in another tab (a step's New webhook,
 * Import signal or Edit in Settings): its make drawer (`makeParam` in the
 * address, `make`) or one record's drawer (`?edit=<id>`, `edit`) opens at
 * once, and the address drops the ask (back to `home`) so a reload doesn't
 * repeat it. A record the list hasn't read (`listed`) is read on its own
 * (`get`); one deleted since the link was made opens nothing, the list being
 * all there is to show; any other failure is said ("Couldn't open the
 * `noun`"). */
export function useOpenAsked<T extends { id: string }>({
  home,
  makeParam,
  make,
  listed,
  get,
  edit,
  noun,
}: {
  home: string;
  makeParam: string;
  make: () => void;
  listed: readonly T[];
  get: (id: string) => Promise<ApiResult<T>>;
  edit: (record: T) => void;
  noun: string;
}): void {
  const router = useRouter();
  const params = useSearchParams();
  const notify = useNotification();
  const askedMake = params.get(makeParam) !== null;
  const askedEdit = params.get(EDIT_PARAM);
  const opened = useRef(false);
  const openAsked = useEffectEvent(async () => {
    router.replace(home);
    if (askedMake) return make();
    if (!askedEdit) return;
    const known = listed.find((record) => record.id === askedEdit);
    if (known) return edit(known);
    const res = await get(askedEdit);
    if (redirectIfUnauthenticated(res)) return;
    if (res.status === RESULT.OK) return edit(res.data);
    if (isGone(res)) return;
    notify({ title: `Couldn't open the ${noun}`, body: res.message, isError: true });
  });
  useEffect(() => {
    if ((!askedMake && !askedEdit) || opened.current) return;
    opened.current = true;
    void openAsked();
  }, [askedMake, askedEdit]);
}
