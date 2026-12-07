"use client";

import { useEffect, useState } from "react";
import { RESULT, feedActions } from "@magpie/api-utils";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { SECTIONS, SECTION_ORDER, type Section } from "./source-sections";

/** A section's standing on this server: offered (its connectors are
 * installed), and what setup it still needs ("" when ready). */
export type SectionStatus = { section: Section; setup: string };

/** The sections this server can take, from `/v1/source-kinds`, in panel
 * order. Until the answer arrives (or if it fails) every section is offered
 * as ready: the batch check still refuses a kind that isn't. */
export function useSourceKinds(): SectionStatus[] {
  const [kinds, setKinds] = useState<Map<string, string> | null>(null);

  useEffect(() => {
    let live = true;
    async function load() {
      const res = await feedActions.sourceKinds();
      if (!live || redirectIfUnauthenticated(res) || res.status !== RESULT.OK) return;
      setKinds(new Map(res.data.items.map((item) => [item.kind, item.ready ? "" : item.setup])));
    }
    void load();
    return () => {
      live = false;
    };
  }, []);

  return SECTION_ORDER.flatMap((section) => {
    if (!kinds) return [{ section, setup: "" }];
    const { specKinds } = SECTIONS[section];
    if (!specKinds.every((kind) => kinds.has(kind))) return [];
    const setup = specKinds.map((kind) => kinds.get(kind)).find(Boolean) ?? "";
    return [{ section, setup }];
  });
}
