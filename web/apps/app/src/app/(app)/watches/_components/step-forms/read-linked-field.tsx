"use client";

import { Checkbox } from "@magpie/ui";

/** "Read linked articles", a step's Advanced setting: a checkbox with its
 * label and a line saying what reading does for this kind (`hint`). */
export function ReadLinkedField({
  id,
  checked,
  hint,
  onChange,
}: {
  id: string;
  checked: boolean;
  hint: string;
  onChange: (checked: boolean) => void;
}) {
  return (
    <div className="flex gap-3">
      <Checkbox
        id={id}
        checked={checked}
        aria-describedby={`${id}-hint`}
        className="relative top-0.5"
        onChange={(event) => onChange(event.target.checked)}
      />
      <div>
        {/* A block on its own 20px line: inline, it sat on the 24px line
            of the text around it, 3px below the box's middle. */}
        <label htmlFor={id} className="block text-sm font-medium text-foreground">
          Read linked articles
        </label>
        <p id={`${id}-hint`} className="text-sm text-muted">
          {hint}
        </p>
      </div>
    </div>
  );
}
