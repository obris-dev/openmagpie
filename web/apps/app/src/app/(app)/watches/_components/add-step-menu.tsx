"use client";

import { PlusIcon } from "@heroicons/react/16/solid";
import type { WatchActionKind } from "@magpie/schema";
import { Dialog, Dropdown, DropdownButton, DropdownItem, DropdownMenu, buttonClasses, cn } from "@magpie/ui";

import { STEP_KINDS } from "../_lib/step-forms";
import { kindLabel } from "../_lib/steps";
import { STEP_EDITORS } from "./step-forms";

/** Where the Add a step control sits: on the line between two steps (or above
 * the first), shown on hover or focus (not on a phone, which has no hover: a
 * step's menu adds above or below it there); as a button (an empty watch's);
 * or quiet, after the last step. */
export const ADD_AT = { LINE: "line", BUTTON: "button", END: "end" } as const;
export type AddAt = (typeof ADD_AT)[keyof typeof ADD_AT];

/** "+ Add a step", opening the kinds to pick from (DESIGN.md, "Editing a
 * watch's steps"): one with a form opens its drawer; one without is listed,
 * greyed, with its reason. */
export function AddStepMenu({
  at,
  label,
  onPick,
}: {
  at: AddAt;
  /** The control's name for a screen reader ("Add a step before step 2"). */
  label: string;
  onPick: (kind: WatchActionKind) => void;
}) {
  const trigger =
    at === ADD_AT.LINE ? (
      <DropdownButton
        aria-label={label}
        className={cn(
          // Above the line it marks (`relative`), which is drawn under it.
          "relative ml-10 inline-flex items-center gap-1 rounded-full border border-hairline bg-surface py-0.5 pr-2 pl-1.5 text-xs text-muted",
          "opacity-0 transition-opacity group-hover/insert:opacity-100 focus-visible:opacity-100 data-open:opacity-100",
          "group-hover/insert:border-accent group-hover/insert:text-foreground focus-visible:outline-2 focus-visible:outline-focus",
          "data-open:border-accent data-open:text-foreground",
        )}
      >
        <PlusIcon aria-hidden className="size-3.5" />
        Add a step
      </DropdownButton>
    ) : (
      <DropdownButton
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
                {ready ? STEP_KINDS[kind].description : "Not available yet"}
              </span>
            </DropdownItem>
          );
        })}
      </DropdownMenu>
    </Dropdown>
  );
}

/** The line between two steps (or above the first) that holds an Add a step:
 * a strip over the hairline that shows it on hover or focus, marking the line
 * where the step would go. */
export function InsertLine({ before, onPick }: { before: number; onPick: (kind: WatchActionKind) => void }) {
  return (
    <div
      className={cn(
        "group/insert absolute inset-x-0 -top-3 z-20 flex h-6 items-center max-sm:hidden",
        "before:absolute before:inset-x-0 before:top-1/2 before:h-0.5 before:-translate-y-1/2 before:content-['']",
        "has-[[data-open]]:before:bg-accent hover:before:bg-accent has-[:focus-visible]:before:bg-accent",
      )}
    >
      <AddStepMenu at={ADD_AT.LINE} label={`Add a step before step ${before}`} onPick={onPick} />
    </div>
  );
}

/** The kinds as a list to pick from, for a step's menu's "Add a step above /
 * below" (the dialog a phone uses in place of the line's menu). */
export function AddStepDialog({
  open,
  onClose,
  onPick,
}: {
  open: boolean;
  onClose: () => void;
  onPick: (kind: WatchActionKind) => void;
}) {
  return (
    <Dialog open={open} onClose={onClose} title="Add a step">
      <ul className="-mx-2 space-y-1">
        {(Object.keys(STEP_KINDS) as WatchActionKind[]).map((kind) => {
          const ready = STEP_EDITORS[kind] !== null;
          return (
            <li key={kind}>
              <button
                type="button"
                disabled={!ready}
                onClick={() => onPick(kind)}
                className="block min-h-11 w-full rounded-md px-2 py-2 text-left hover:bg-wash focus-visible:outline-2 focus-visible:outline-focus disabled:opacity-40 disabled:hover:bg-transparent"
              >
                <span className="block text-sm font-medium text-foreground">{kindLabel(kind)}</span>
                <span className="block text-xs text-muted">
                  {ready ? STEP_KINDS[kind].description : "Not available yet"}
                </span>
              </button>
            </li>
          );
        })}
      </ul>
    </Dialog>
  );
}
