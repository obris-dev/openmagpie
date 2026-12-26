"use client";

import type { ComponentProps } from "react";
import { useRouter } from "next/navigation";

import { PageHeader } from "../../_components/page-header";
import type { StepWire } from "../_lib/steps";
import { STEP_MENU } from "../_lib/step-forms";
import { editableKind } from "./step-forms";
import { StepEditors, useStepControls } from "./use-step-controls";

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
  // The same controls as the watch page's rows. Gone after a remove (or found
  // deleted elsewhere), the page goes back to its watch: replaced, not pushed,
  // so Back doesn't restore the removed step's page from the router's cache.
  const controls = useStepControls({ watchId, watchName, onLeave: () => router.replace(parent.href) });
  const kind = editableKind(step.kind);

  return (
    <>
      <PageHeader
        {...header}
        parent={parent}
        title={name}
        secondary={[
          ...(kind ? [{ label: STEP_MENU.EDIT, onSelect: () => controls.open({ kind, number, step }), shown: true as const }] : []),
          {
            label: STEP_MENU.REMOVE,
            onSelect: () => controls.remove({ id: step.id, name, waiting, last }),
            danger: true,
          },
        ]}
      />
      <StepEditors controls={controls} />
    </>
  );
}
