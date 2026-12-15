"use client";

import { useEffect, useState } from "react";
import { RESULT, watchActions } from "@magpie/api-utils";
import type { StepInputsResponse, WatchActionKind } from "@magpie/schema";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";

/** What a step of `kind` on the watch can take (the post's fields and every
 * step's outputs), read once as its form opens. */
export type StepInputsRead =
  | { status: "loading" }
  | { status: "ok"; inputs: StepInputsResponse }
  | { status: "error" };

export function useStepInputs(watchId: string, kind: WatchActionKind): StepInputsRead {
  const [read, setRead] = useState<StepInputsRead>({ status: "loading" });

  useEffect(() => {
    let live = true;
    async function load() {
      const res = await watchActions.stepInputs(watchId, kind);
      if (!live || redirectIfUnauthenticated(res)) return;
      setRead(res.status === RESULT.OK ? { status: "ok", inputs: res.data } : { status: "error" });
    }
    void load();
    return () => {
      live = false;
    };
  }, [watchId, kind]);

  return read;
}
