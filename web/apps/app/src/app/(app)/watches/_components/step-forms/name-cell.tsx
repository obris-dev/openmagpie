"use client";

import { Input } from "@magpie/ui";

import { SECOND_CELL, cell } from "@/app/_lib/row-list";
import { FIELD_NAME_MAX, rowKey, type NamedRow } from "../../_lib/step-forms";

/** A row's name, its second box: what it's saved as, typed as a phrase, with
 * the line under it saying the key it's saved as when that differs ("Saved
 * as company_name", GitHub's pattern: nothing changes as it's typed), or its
 * error; a name saved as typed (`keyed` false: a Slack card's line label)
 * has no such line. Medium, so the names stand out down the column. */
export function NameCell({
  row,
  number,
  nameId,
  error,
  keyed = true,
  label,
  describedBy,
  focus,
  openFocus,
  onChange,
}: {
  row: NamedRow;
  number: number;
  nameId: string;
  error?: string;
  keyed?: boolean;
  /** What a screen reader calls the box, "Field 2 name" unless given. */
  label?: string;
  /** Ids read before the note (a row's source). */
  describedBy?: string;
  /** Just added: it takes the focus as it appears. */
  focus?: boolean;
  /** The drawer's first focus as it opens (a new step's first row). */
  openFocus?: boolean;
  onChange: (name: string) => void;
}) {
  const key = rowKey(row);
  const savedAs = keyed && key && key !== row.name ? key : null;
  return (
    <div className={SECOND_CELL}>
      <Input
        id={nameId}
        aria-label={label ?? `Field ${number} name`}
        aria-describedby={[describedBy, `${nameId}-note`].filter(Boolean).join(" ")}
        autoFocus={focus}
        data-autofocus={openFocus || undefined}
        maxLength={FIELD_NAME_MAX}
        // What goes in it, never a sample value: the name labels what's
        // found, it isn't something in the post.
        placeholder="What to call it"
        value={row.name}
        invalid={Boolean(error)}
        className={cell(Boolean(error), "font-medium placeholder:font-normal")}
        onChange={(event) => onChange(event.target.value)}
      />
      <p id={`${nameId}-note`} className="px-3 pb-1.5 text-xs empty:hidden max-sm:-mt-1">
        {error ? (
          <span role="alert" className="text-danger">
            {error}
          </span>
        ) : savedAs ? (
          <span className="text-muted">
            Saved as <span className="font-mono text-xs text-foreground">{savedAs}</span>
          </span>
        ) : null}
      </p>
    </div>
  );
}
