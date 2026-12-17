"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { RESULT, webRoutes, webhookActions } from "@magpie/api-utils";
import type { WebhookStepsResponse } from "@magpie/schema";
import { MetaLine, cn, formatCount } from "@magpie/ui";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { LIST_FRAME } from "@/app/_lib/row-list";

/** The steps that send to saved webhook `id`, read while `active`:
 * undefined until the read lands, null when it failed (the server still
 * refuses a delete). */
export function useWebhookSteps(id: string | null, active: boolean): WebhookStepsResponse | null | undefined {
  const [read, setRead] = useState<WebhookStepsResponse | null | undefined>(undefined);
  useEffect(() => {
    if (!id || !active) return;
    let superseded = false;
    async function load() {
      const res = await webhookActions.steps(id!);
      if (superseded || redirectIfUnauthenticated(res)) return;
      setRead(res.status === RESULT.OK ? res.data : null);
    }
    void load();
    return () => {
      superseded = true;
    };
  }, [id, active]);
  return read;
}

/** Each step that sends to a webhook: its watch (a link) | its place, and
 * how many more past those named. */
export function WebhookStepList({ used }: { used: WebhookStepsResponse }) {
  const steps = used.steps ?? [];
  const more = (used.step_count ?? 0) - steps.length;
  return (
    <ul className={cn(LIST_FRAME, "divide-y divide-hairline")}>
      {steps.map((step) => (
        <li key={step.id} className="px-3 py-2">
          <MetaLine
            items={[
              {
                key: "watch",
                content: (
                  <Link href={webRoutes.watch(step.watch_id)} className="text-accent hover:underline">
                    {step.watch_name}
                  </Link>
                ),
              },
              { key: "step", content: <span className="text-muted">Step {step.rank + 1}</span> },
            ]}
          />
        </li>
      ))}
      {more > 0 && <li className="px-3 py-2 text-muted">and {formatCount(more)} more</li>}
    </ul>
  );
}
