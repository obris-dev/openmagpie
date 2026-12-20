"use client";

import { useState, type ComponentProps } from "react";
import { useRouter } from "next/navigation";

import { useDrawer } from "@/app/_lib/use-drawer";
import { PageHeader } from "../../_components/page-header";
import type { StepWire } from "../_lib/steps";
import { RemoveStepDialog, type RemovedStep } from "./remove-step-dialog";
import { StepDrawer } from "./step-drawer";
import { editableKind } from "./step-forms";

/** A step page's header with its actions, as the feed page's: Edit (where
 * the step's kind has a form; the same drawer as the watch page, and saving
 * re-reads this page) and Remove step (the same confirm; the step's page is
 * gone after, so it goes back to its watch). Buttons on a wide screen, the
 * "⋯" menu on a phone. Adding a step stays on the watch page, which shows
 * the chain. */
export function StepHeader({
  watchId,
  watchName,
  step,
  name,
  number,
  last,
  waiting,
  parent,
  ...header
}: Omit<ComponentProps<typeof PageHeader>, "title" | "parent" | "secondary" | "actions"> & {
  watchId: string;
  watchName: string;
  step: StepWire;
  /** Its name ("Step 2: Filter"), the page's title. */
  name: string;
  /** Its place in the chain (1-based). */
  number: number;
  last: boolean;
  /** Its waiting runs, for the remove confirm; null when unread. */
  waiting: number | null;
  /** Its watch, the parent link: also where a remove goes back to (with the
   * page's range). */
  parent: { label: string; href: string };
}) {
  const router = useRouter();
  const drawer = useDrawer();
  const [removing, setRemoving] = useState<RemovedStep | null>(null);
  const kind = editableKind(step.kind);

  return (
    <>
      <PageHeader
        {...header}
        parent={parent}
        title={name}
        secondary={[
          ...(kind ? [{ label: "Edit", onSelect: drawer.show }] : []),
          {
            label: "Remove step",
            onSelect: () => setRemoving({ id: step.id, name, waiting, last }),
            danger: true,
          },
        ]}
      />
      {drawer.mounted && kind && (
        <StepDrawer
          key={drawer.key}
          watchId={watchId}
          watchName={watchName}
          target={{ kind, number, step }}
          open={drawer.open}
          onClose={drawer.close}
          afterLeave={drawer.afterLeave}
          onGone={() => router.replace(parent.href)}
        />
      )}
      <RemoveStepDialog
        step={removing}
        onClose={() => setRemoving(null)}
        // Replaced, not pushed: Back would otherwise restore the removed
        // step's page from the router's cache.
        onRemoved={() => router.replace(parent.href)}
      />
    </>
  );
}
