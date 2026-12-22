"use client";

import { useEffect, useEffectEvent, useRef } from "react";
import { PlusIcon } from "@heroicons/react/16/solid";
import type { WatchActionKind } from "@magpie/schema";
import { Dialog, Dropdown, DropdownButton, DropdownItem, DropdownMenu, buttonClasses, cn } from "@magpie/ui";

import { NOT_AVAILABLE_YET, STEP_KINDS } from "../_lib/step-forms";
import { kindLabel } from "../_lib/steps";
import { STEP_EDITORS } from "./step-forms";
import { ROW_CONTROL_ATTR } from "@/app/_lib/row-link";

/** Where the Add a step control sits: on the line between two steps (or above
 * the first), shown on hover or focus (not on a phone, which has no hover: a
 * step's menu adds above or below it there); as a button (an empty watch's);
 * or quiet, after the last step. */
export const ADD_AT = { LINE: "line", BUTTON: "button", END: "end" } as const;
export type AddAt = (typeof ADD_AT)[keyof typeof ADD_AT];

/** "+ Add a step", opening the kinds to pick from (DESIGN.md, "Editing a
 * watch's steps"): one with a form opens its drawer; one without is listed,
 * greyed, with its reason. `openOnLoad` opens it as a click would (a link
 * asking for a step, `?add=step`), then calls `onOpened`, so the caller can
 * drop the ask: another menu mounting later (the end one, once the first step
 * is saved) must not open too. */
export function AddStepMenu({
  at,
  label,
  onPick,
  openOnLoad = false,
  onOpened,
}: {
  at: AddAt;
  /** The control's name for a screen reader ("Add a step before step 2"). */
  label: string;
  onPick: (kind: WatchActionKind) => void;
  openOnLoad?: boolean;
  onOpened?: () => void;
}) {
  const button = useRef<HTMLButtonElement>(null);
  const opened = useEffectEvent(() => onOpened?.());
  useEffect(() => {
    if (!openOnLoad) return;
    button.current?.click();
    opened();
  }, [openOnLoad]);
  const trigger =
    at === ADD_AT.LINE ? (
      <DropdownButton
        aria-label={label}
        className={cn(
          // Above the line it marks (`relative`), which is drawn under it.
          "relative ml-10 inline-flex items-center gap-1 rounded-full border border-hairline bg-surface py-0.5 pr-2 pl-1.5 text-xs text-muted",
          "opacity-0 transition-opacity group-hover/insert:opacity-100 focus-visible:opacity-100 data-open:opacity-100",
          "group-hover/insert:border-signal group-hover/insert:text-foreground",
          "data-open:border-signal data-open:text-foreground",
        )}
      >
        <PlusIcon aria-hidden className="size-3.5" />
        Add a step
      </DropdownButton>
    ) : (
      <DropdownButton
        ref={button}
        aria-label={label}
        className={buttonClasses({ variant: at === ADD_AT.BUTTON ? "outline" : "ghost", size: "sm" }, "gap-1.5")}
      >
        <PlusIcon aria-hidden className="size-4" />
        Add a step
      </DropdownButton>
    );

  return (
    <Dropdown>
      {trigger}
      <DropdownMenu anchor="bottom start" className="w-72">
        {(Object.keys(STEP_KINDS) as WatchActionKind[]).map((kind) => {
          const ready = STEP_EDITORS[kind] !== null;
          return (
            <DropdownItem key={kind} disabled={!ready} onClick={() => onPick(kind)}>
              <span className="block">{kindLabel(kind)}</span>
              <span className="block text-xs font-normal text-muted">
                {ready ? STEP_KINDS[kind].description : NOT_AVAILABLE_YET}
              </span>
            </DropdownItem>
          );
        })}
      </DropdownMenu>
    </Dropdown>
  );
}

/** The line between two steps, unlit: lit with the brand teal where a step would
 * be added (`InsertLine`) or dropped (`step-drag.tsx`). */
export const STEP_LINE =
  "before:absolute before:inset-x-0 before:top-1/2 before:h-0.5 before:-translate-y-1/2 before:content-['']";

/** The line between two steps (or above the first) that holds an Add a step:
 * a strip over the hairline that shows it on hover or focus, marking the line
 * where the step would go. */
export function InsertLine({ before, onPick }: { before: number; onPick: (kind: WatchActionKind) => void }) {
  return (
    <div
      // Its own control: a press on the line, off its button, never drags the row.
      {...ROW_CONTROL_ATTR}
      className={cn(
        "group/insert absolute inset-x-0 -top-3 z-20 flex h-6 items-center max-sm:hidden",
        STEP_LINE,
        "has-[[data-open]]:before:bg-signal hover:before:bg-signal has-[:focus-visible]:before:bg-signal",
      )}
    >
      <AddStepMenu at={ADD_AT.LINE} label={`Add a step before step ${before}`} onPick={onPick} />
    </div>
  );
}

/** The kinds as a list to pick from, for a step's menu's "Add step above /
 * below" (the dialog a phone uses in place of the line's menu), or for a link
 * that asks for one role's kinds (`kinds`, Activity's "Add a delivery"). */
export function AddStepDialog({
  open,
  onClose,
  onPick,
  kinds = Object.keys(STEP_KINDS) as WatchActionKind[],
  title = "Add a step",
}: {
  open: boolean;
  onClose: () => void;
  onPick: (kind: WatchActionKind) => void;
  /** The kinds offered (all, by default), in the menu's order. */
  kinds?: readonly WatchActionKind[];
  /** Its heading: "Add a delivery" when it offers one role's kinds. */
  title?: string;
}) {
  return (
    <Dialog open={open} onClose={onClose} title={title}>
      <ul className="-mx-2 space-y-1">
        {kinds.map((kind) => {
          const ready = STEP_EDITORS[kind] !== null;
          return (
            <li key={kind}>
              <button
                type="button"
                disabled={!ready}
                onClick={() => onPick(kind)}
                className="block min-h-11 w-full rounded-sm px-2 py-2 text-left hover:bg-wash disabled:opacity-40 disabled:hover:bg-transparent"
              >
                <span className="block text-sm font-medium text-foreground">{kindLabel(kind)}</span>
                <span className="block text-xs text-muted">
                  {ready ? STEP_KINDS[kind].description : NOT_AVAILABLE_YET}
                </span>
              </button>
            </li>
          );
        })}
      </ul>
    </Dialog>
  );
}
