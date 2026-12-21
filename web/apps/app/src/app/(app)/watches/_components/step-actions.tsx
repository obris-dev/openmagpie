"use client";

import { PencilIcon } from "@heroicons/react/16/solid";
import { EllipsisHorizontalIcon } from "@heroicons/react/20/solid";
import { Button, Dropdown, DropdownButton, DropdownItem, DropdownMenu } from "@magpie/ui";

import { ROW_ICON_BUTTON } from "@/app/_lib/icon-button";
import { ABOVE_ROW_LINK } from "@/app/_lib/row-link";
import { STEP_MENU } from "../_lib/step-forms";

/** A step's controls on the watch page: Edit, where its kind has a form, and
 * a menu that adds a step above or below it (a phone's way in, with no hover
 * for the lines between steps; none at the step cap), moves it a place (the
 * way a phone and a keyboard move one; a move it can't make, up at the top
 * or down at the bottom, isn't offered), and removes it. Above the row's
 * stretched link, so they take their own clicks. */
export function StepActions({
  name,
  onEdit,
  onAdd,
  onMove,
  onRemove,
}: {
  /** "Step 2: Webhook", naming the step for a screen reader. */
  name: string;
  onEdit: (() => void) | null;
  /** Add a step next to this one: above (`true`) or below it. */
  onAdd: ((above: boolean) => void) | null;
  /** Move it a place up or down, where it can go that way. */
  onMove: { up: (() => void) | null; down: (() => void) | null };
  onRemove: () => void;
}) {
  return (
    <div className={`${ABOVE_ROW_LINK} -my-1 flex shrink-0 items-start gap-1`}>
      {onEdit && (
        <Button variant="ghost" size="sm" onClick={onEdit} aria-label={`Edit ${name}`} className="gap-1.5 max-sm:size-11">
          <PencilIcon aria-hidden className="size-4" />
          <span className="max-sm:sr-only">{STEP_MENU.EDIT}</span>
        </Button>
      )}
      <Dropdown>
        <DropdownButton
          aria-label={`${name} actions`}
          className={ROW_ICON_BUTTON}
        >
          <EllipsisHorizontalIcon aria-hidden className="size-5" />
        </DropdownButton>
        <DropdownMenu>
          {onAdd && (
            <>
              <DropdownItem onClick={() => onAdd(true)}>{STEP_MENU.ADD_ABOVE}</DropdownItem>
              <DropdownItem onClick={() => onAdd(false)}>{STEP_MENU.ADD_BELOW}</DropdownItem>
            </>
          )}
          {onMove.up && <DropdownItem onClick={onMove.up}>{STEP_MENU.MOVE_UP}</DropdownItem>}
          {onMove.down && <DropdownItem onClick={onMove.down}>{STEP_MENU.MOVE_DOWN}</DropdownItem>}
          <DropdownItem onClick={onRemove} className="text-danger">
            {STEP_MENU.REMOVE}
          </DropdownItem>
        </DropdownMenu>
      </Dropdown>
    </div>
  );
}
