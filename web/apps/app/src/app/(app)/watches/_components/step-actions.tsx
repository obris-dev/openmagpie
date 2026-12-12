"use client";

import { EllipsisHorizontalIcon, PencilIcon } from "@heroicons/react/16/solid";
import { Button, Dropdown, DropdownButton, DropdownItem, DropdownMenu } from "@magpie/ui";

import { ABOVE_ROW_LINK } from "@/app/_lib/row-link";

/** A step's controls on the watch page: Edit, where its kind has a form, and
 * a menu that adds a step above or below it (a phone's way in, with no hover
 * for the lines between steps; none at the step cap) and removes it. Above
 * the row's stretched link, so they take their own clicks. */
export function StepActions({
  name,
  onEdit,
  onAdd,
  onRemove,
}: {
  /** "Step 2: Webhook", naming the step for a screen reader. */
  name: string;
  onEdit: (() => void) | null;
  /** Add a step next to this one: above (`true`) or below it. */
  onAdd: ((above: boolean) => void) | null;
  onRemove: () => void;
}) {
  return (
    <div className={`${ABOVE_ROW_LINK} -my-1 flex shrink-0 items-start gap-1`}>
      {onEdit && (
        <Button variant="ghost" size="sm" onClick={onEdit} aria-label={`Edit ${name}`} className="gap-1.5 max-sm:size-11">
          <PencilIcon aria-hidden className="size-4" />
          <span className="max-sm:sr-only">Edit</span>
        </Button>
      )}
      <Dropdown>
        <DropdownButton
          aria-label={`${name} actions`}
          className="inline-grid size-7 place-items-center rounded-md text-muted hover:bg-wash hover:text-foreground focus-visible:outline-2 focus-visible:outline-focus data-open:bg-wash max-sm:size-11"
        >
          <EllipsisHorizontalIcon aria-hidden className="size-4" />
        </DropdownButton>
        <DropdownMenu>
          {onAdd && (
            <>
              <DropdownItem onClick={() => onAdd(true)}>Add a step above</DropdownItem>
              <DropdownItem onClick={() => onAdd(false)}>Add a step below</DropdownItem>
            </>
          )}
          <DropdownItem onClick={onRemove} className="text-danger">
            Remove step
          </DropdownItem>
        </DropdownMenu>
      </Dropdown>
    </div>
  );
}
