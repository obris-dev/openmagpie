"use client";

import { useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { ADD_ASK, ADD_PARAM, webRoutes } from "@magpie/api-utils";
import type { WatchActionKind, WatchRunSummary, WatchStepRunCounts } from "@magpie/schema";
import { CompactCount, EmptyState, MetaLine, cn } from "@magpie/ui";

import { ABOVE_ROW_LINK, LINK_ROW, ROW_LINK, ROW_LINK_ATTR } from "@/app/_lib/row-link";
import { TOUCH_TARGET } from "@/app/_lib/touch";
import { useOpenOnLoad } from "@/app/_lib/use-open-on-load";
import { PATH_MAX_ACTIONS, ROLE_WORDS, insertRank, isAddableRole, kindsOf, movesOf } from "../_lib/step-forms";
import { bindStep, countOutcomes, shownOutcome, stepName, stepOutcomes, stepPrefix, waitingOf, type StepBody, type StepWire } from "../_lib/steps";
import type { RangeQuery } from "@/app/_lib/range";
import { useWatch } from "../_lib/watch-context";
import { useRange } from "@/app/_lib/use-range";
import { useStepMove } from "../_lib/use-step-move";
import { ADD_AT, AddStepDialog, AddStepMenu, InsertLine } from "./add-step-menu";
import { Chips } from "./named-list";
import { StepActions } from "./step-actions";
import { StepDragList, StepDragRow, useDragging } from "./step-drag";
import { editableKind } from "./step-forms";
import { StepNumber } from "./step-number";
import { StepEditors, useStepControls } from "./use-step-controls";

/** The Steps tab: the watch's chain, in the order each post runs through it.
 * The numbers are that order. How each kind of step reads comes from the
 * step registry (`_lib/steps/`), never from this component. Under each,
 * what its runs came to (the watch summary), when that could be read. The
 * whole row opens the step's own page (its runs). Steps are added on the
 * line where they go, edited, moved (from the menu, or dragged by mouse)
 * and removed in place (DESIGN.md, "Editing a watch's steps"). */
export function WatchSteps({ summary }: { summary: WatchRunSummary | null }) {
  const watch = useWatch();
  // The page's range: a step's page opens on the same one.
  const range = useRange().query;
  // The steps as the list shows them: moves not yet in a read laid over it.
  const { steps, move, refused, said } = useStepMove();
  // A watch's only step has nowhere to go: no grip, no grab hand.
  const movable = steps.length > 1;
  const runs = new Map(summary?.steps?.map((counts) => [counts.id, counts]));
  const controls = useStepControls({ watchId: watch.id, watchName: watch.name });
  // A kind being picked from a step's menu: for before step `before` (null:
  // after the last), from `kinds` (all, when not given), under `title`. Kept
  // while the dialog closes (`pickOpen`), so it doesn't change as it fades.
  const [picking, setPicking] = useState<{ before: number | null; kinds?: WatchActionKind[]; title?: string } | null>(
    null,
  );
  const [pickOpen, setPickOpen] = useState(false);
  function pick(asked: NonNullable<typeof picking>) {
    setPicking(asked);
    setPickOpen(true);
  }
  const full = steps.length >= PATH_MAX_ACTIONS;

  /** Add a step of `kind` before step `before` (none: at the end). */
  function add(kind: WatchActionKind, before: number | null) {
    controls.open({ kind, number: before ?? steps.length + 1, rank: insertRank(before) });
  }

  // Opened from a link asking for a step (Activity's guide and empty lists),
  // at the end of the chain: any kind (`?add=step`), the Add a step menu,
  // open; one role (`?add=filter`), its kind's drawer, or a choice of its
  // kinds when it has several. A full chain takes no more.
  const asked = useSearchParams().get(ADD_PARAM);
  const [menuAsked, setMenuAsked] = useState(false);
  useOpenOnLoad(
    asked !== null,
    () => {
      // A full chain takes no more; a value no link sends opens nothing.
      if (full) return;
      if (asked === ADD_ASK.STEP) return setMenuAsked(true);
      if (!isAddableRole(asked)) return;
      const kinds = kindsOf(asked);
      const [only] = kinds;
      if (kinds.length === 1 && only) add(only, null);
      else pick({ before: null, kinds, title: ROLE_WORDS[asked].add });
    },
    webRoutes.watch(watch.id, range),
  );

  const editors = (
    <>
      <StepEditors controls={controls} />
      <AddStepDialog
        open={pickOpen}
        kinds={picking?.kinds}
        title={picking?.title}
        onClose={() => setPickOpen(false)}
        onPick={(kind) => {
          const before = picking?.before ?? null;
          setPickOpen(false);
          add(kind, before);
        }}
      />
    </>
  );

  if (steps.length === 0) {
    return (
      <>
        <EmptyState title="No steps yet">
          <AddStepMenu
            at={ADD_AT.BUTTON}
            label="Add a step"
            onPick={(kind) => add(kind, null)}
            openOnLoad={menuAsked}
            onOpened={() => setMenuAsked(false)}
          />
        </EmptyState>
        {editors}
      </>
    );
  }

  return (
    <>
      <StepDragList
        ids={steps.map((step) => step.id)}
        onMove={move}
        overlay={(id) => {
          const index = steps.findIndex((step) => step.id === id);
          const step = steps[index];
          return step ? <StepLifted number={index + 1} step={step} /> : null;
        }}
      >
        <ol className="divide-y divide-hairline">
          {steps.map((step, index) => {
            const shown = bindStep(step).display;
            // A step the summary doesn't have (the chain changed between the two
            // reads) shows no counts rather than false zeros.
            const counts = runs.get(step.id);
            const number = index + 1;
            const name = stepName(number, shown.label);
            const kind = editableKind(step.kind);
            const waiting = waitingOf(counts);
            const can = movesOf(index, steps.length);
            return (
              // The whole row opens the step's page: its label's link is stretched
              // over the row (one link per step for a screen reader, a large tap
              // target, the counts still readable on top of it).
              <StepDragRow
                key={step.id}
                id={step.id}
                index={index}
                last={number === steps.length}
                movable={movable}
                refused={refused.has(step.id)}
                className={cn(LINK_ROW, "flex gap-4 py-4")}
              >
                {!full && <AddLine before={number} onPick={(picked) => add(picked, number)} />}
                <StepNumber n={number} grip={movable} />
                <div className="min-w-0 flex-1 space-y-1.5">
                  <div className="flex flex-wrap items-baseline gap-x-2.5 gap-y-1">
                    <Link
                      href={webRoutes.watchStep(watch.id, step.id, range)}
                      {...ROW_LINK_ATTR}
                      // The row drags by mouse, so it shows the grab hand, not a link's pointer.
                      className={cn(ROW_LINK, movable && "cursor-grab", "font-semibold text-foreground")}
                    >
                      {/* The number beside it is hidden from screen readers, so
                          the link names its step: "Step 2: Webhook". */}
                      <span className="sr-only">{stepPrefix(number)}</span>
                      {shown.label}
                    </Link>
                    <MetaLine
                      className="text-xs text-muted"
                      items={shown.facts.map((fact) => ({ key: fact, content: fact }))}
                    />
                  </div>
                  <StepBodyView body={shown.body} />
                  {counts && (
                    <StepRuns
                      watchId={watch.id}
                      step={step}
                      label={shown.label}
                      counts={counts}
                      watchPaused={!watch.is_active}
                      range={range}
                    />
                  )}
                </div>
                {/* Its own column, so a label and facts that wrap never push the
                    controls onto a line of their own. */}
                <StepActions
                  name={name}
                  onEdit={kind ? () => controls.open({ kind, number, step }) : null}
                  onAdd={
                    full
                      ? null
                      : (above) => pick({ before: above ? number : number < steps.length ? number + 1 : null })
                  }
                  onMove={{
                    up: can.up ? () => move(step.id, index - 1) : null,
                    down: can.down ? () => move(step.id, index + 1) : null,
                  }}
                  onRemove={() => controls.remove({ id: step.id, name, waiting, last: number === steps.length })}
                />
              </StepDragRow>
            );
          })}
        </ol>
      </StepDragList>
      {/* Where a moved step went, for a screen reader (a sighted reader sees the order). */}
      <p role="status" className="sr-only">
        {said}
      </p>
      <div className="pt-3">
        {full ? (
          <p className="text-sm text-muted">At most {PATH_MAX_ACTIONS} steps</p>
        ) : (
          <AddStepMenu
            at={ADD_AT.END}
            label="Add a step at the end"
            onPick={(kind) => add(kind, null)}
            openOnLoad={menuAsked}
            onOpened={() => setMenuAsked(false)}
          />
        )}
      </div>
      {editors}
    </>
  );
}

/** The line above a step that adds one there, out of the way while a step is
 * dragged (the line then marks where it would drop). */
function AddLine(props: { before: number; onPick: (kind: WatchActionKind) => void }) {
  return useDragging() ? null : <InsertLine {...props} />;
}

/** The copy of a step that follows the pointer while it's dragged: its
 * number, label and facts. */
function StepLifted({ number, step }: { number: number; step: StepWire }) {
  const shown = bindStep(step).display;
  return (
    <div className="flex items-baseline gap-4">
      <StepNumber n={number} />
      <span className="font-semibold text-foreground">{shown.label}</span>
      <MetaLine className="text-xs text-muted" items={shown.facts.map((fact) => ({ key: fact, content: fact }))} />
    </div>
  );
}

/** A step's runs as counts in its kind's words: "18 passed | 394 filtered
 * out | 0 failed | 3 waiting". Each opens the step's page on its tab: above
 * the row's stretched link (`z-20` over its `z-10`), with a hit area. */
function StepRuns({
  watchId,
  step,
  label,
  counts,
  watchPaused,
  range,
}: {
  watchId: string;
  step: StepWire;
  label: string;
  counts: WatchStepRunCounts;
  watchPaused: boolean;
  /** The page's range, which each count's tab opens on. */
  range: RangeQuery;
}) {
  return (
    <MetaLine
      label={`${label} runs`}
      className="text-[13px] text-muted"
      items={countOutcomes(stepOutcomes(step), counts).map((outcome) => ({
        key: outcome.key,
        // Non-breaking spaces keep a count with its words ("394 filtered out").
        content: (
          <Link
            href={webRoutes.watchStep(watchId, step.id, { ...range, outcome: outcome.key })}
            className={cn(
              TOUCH_TARGET,
              ABOVE_ROW_LINK,
              "rounded-sm hover:text-foreground hover:underline",
            )}
          >
            <CompactCount n={outcome.count} className="font-semibold tabular-nums text-foreground" />
            {`\u00a0${shownOutcome(outcome, { watchPaused }).label.replaceAll(" ", "\u00a0")}`}
          </Link>
        ),
      }))}
    />
  );
}

function StepBodyView({ body }: { body: StepBody }) {
  switch (body.kind) {
    case "quote":
      // Two lines here; the step's page shows the whole of it.
      return <p className="line-clamp-2 max-w-prose text-foreground [overflow-wrap:anywhere]">{body.text}</p>;
    case "code":
      return <p className="break-all font-mono text-[13px] text-foreground">{body.text}</p>;
    case "chips":
      return <Chips items={body.items} />;
    case "none":
      return null;
  }
}
