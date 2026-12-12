"use client";

import { useState } from "react";
import { PlusIcon, XMarkIcon } from "@heroicons/react/16/solid";
import { AdvancedSettings, FormField, Input, Textarea, cn } from "@magpie/ui";

import { REMOVE_ICON_BUTTON } from "@/app/_lib/icon-button";
import {
  EXTRACT_FIELD,
  EXTRACT_FORM,
  EXTRACT_MAX_FIELDS,
  ROW_PART,
  fieldRow,
  rowKey,
  rowPath,
  type ExtractValues,
  type FieldRow,
} from "../../_lib/step-forms";
import { ModelField } from "./model-field";
import { ReadLinkedField } from "./read-linked-field";
import type { FieldsProps } from "./view";

/** An extract's fields: the fields it pulls out (a name and what goes there,
 * one row each), the instructions for all of them and the model; whether it
 * reads linked pages, on by default, under Advanced. */
export function ExtractFields({ values, onChange, errors, idPrefix, autoFocus }: FieldsProps<ExtractValues>) {
  // The row just added, whose description takes the focus as it appears.
  const [added, setAdded] = useState<string | null>(null);
  const id = (field: string) => `${idPrefix}-${field}`;
  const rows = values.fields;
  const setRows = (fields: FieldRow[]) => onChange({ ...values, fields });
  const listError = errors[EXTRACT_FIELD.FIELDS];

  function add() {
    const row = fieldRow();
    setAdded(row.key);
    setRows([...rows, row]);
  }

  function remove(index: number) {
    setRows(rows.filter((_, at) => at !== index));
    // Its × goes with it: the focus stays in the list, on "Add a field".
    document.getElementById(id("add-field"))?.focus();
  }

  return (
    <div className="space-y-6">
      <div
        role="group"
        aria-labelledby={id(EXTRACT_FIELD.FIELDS)}
        aria-describedby={listError ? undefined : id(`${EXTRACT_FIELD.FIELDS}-hint`)}
        className="space-y-1.5"
      >
        <p id={id(EXTRACT_FIELD.FIELDS)} className="text-sm font-medium text-foreground">
          Fields
        </p>
        {/* Under the heading, not under the list as a single field's hint
            is: a long list would put it far from what it explains. */}
        {listError ? (
          <p role="alert" className="text-xs text-danger">
            {listError}
          </p>
        ) : (
          <p id={id(`${EXTRACT_FIELD.FIELDS}-hint`)} className="text-xs text-muted">
            Each field is one thing to find in a post: the description says what to look for, and the name is what
            the value found is saved as.
          </p>
        )}
        {/* One list, like a table: the column names in its first row (on a
            wide screen; each box is named for a screen reader), a row per
            field, and adding one as its last row. */}
        <div className="overflow-hidden rounded-sm border border-hairline bg-surface">
          <div aria-hidden className={cn(ROW_GRID, "hidden border-b border-hairline bg-wash text-xs text-muted sm:grid")}>
            <span className="px-3 py-1.5">Description</span>
            <span className="border-l border-hairline px-3 py-1.5">Name</span>
          </div>
          <ul className="divide-y divide-hairline">
            {rows.map((row, index) => (
              <FieldRowEditor
                key={row.key}
                row={row}
                number={index + 1}
                nameId={id(rowPath(index, ROW_PART.NAME))}
                descriptionId={id(rowPath(index, ROW_PART.DESCRIPTION))}
                nameError={errors[rowPath(index, ROW_PART.NAME)] ?? errors[`${EXTRACT_FIELD.FIELDS}[${index}]`]}
                descriptionError={errors[rowPath(index, ROW_PART.DESCRIPTION)]}
                focus={row.key === added}
                openFocus={autoFocus && index === 0}
                // An extract needs a field: the only row has no remove.
                onRemove={rows.length > 1 ? () => remove(index) : null}
                onChange={(next) => setRows(rows.map((other, at) => (at === index ? next : other)))}
              />
            ))}
          </ul>
          <div className="border-t border-hairline">
            {rows.length >= EXTRACT_MAX_FIELDS ? (
              <p className="px-3 py-2 text-sm text-muted">At most {EXTRACT_MAX_FIELDS} fields</p>
            ) : (
              <button
                id={id("add-field")}
                type="button"
                onClick={add}
                className="flex w-full items-center gap-1.5 px-3 py-2 text-sm text-muted hover:bg-wash hover:text-foreground focus-visible:bg-wash focus-visible:text-foreground focus-visible:outline-none max-sm:min-h-11"
              >
                <PlusIcon aria-hidden className="size-4" />
                Add a field
              </button>
            )}
          </div>
        </div>
      </div>
      <FormField
        label="Instructions"
        optional
        htmlFor={id(EXTRACT_FIELD.INSTRUCTIONS)}
        hint="Applies to every field: which person or company the post is about, a format, what to do when something's missing."
        error={errors[EXTRACT_FIELD.INSTRUCTIONS]}
      >
        <Textarea
          id={id(EXTRACT_FIELD.INSTRUCTIONS)}
          rows={4}
          maxLength={2048}
          value={values.instructions}
          invalid={Boolean(errors[EXTRACT_FIELD.INSTRUCTIONS])}
          onChange={(event) => onChange({ ...values, instructions: event.target.value })}
        />
      </FormField>
      <ModelField
        id={id(EXTRACT_FIELD.ENGINE)}
        value={values.model}
        error={errors[EXTRACT_FIELD.ENGINE]}
        onChange={(model) => onChange({ ...values, model })}
      />
      <AdvancedSettings changed={EXTRACT_FORM.changed(values)} open={Boolean(errors[EXTRACT_FIELD.READ_LINKED])}>
        <ReadLinkedField
          id={id(EXTRACT_FIELD.READ_LINKED)}
          checked={values.readLinked}
          hint="Read the page a post links to as well as its own text."
          onChange={(readLinked) => onChange({ ...values, readLinked })}
        />
      </AdvancedSettings>
    </div>
  );
}

/** The list's columns from `sm`: the name, what goes there, and the row's
 * remove (written out whole, so Tailwind finds it). */
const ROW_GRID = "sm:grid-cols-[minmax(0,1fr)_minmax(0,10rem)_2rem]";

/** A box inside the list: no frame of its own (the list's hairlines are its
 * edges), the focus ring drawn inside it, and a red one when it's wrong. */
const cell = (invalid: boolean) => cn("rounded-none bg-transparent", !invalid && "ring-0");

/** One field: what to look for, one line that grows as it's written, and its
 * name, which the line under it says it's saved as when that differs (the
 * result key, GitHub's pattern: nothing changes as it's typed). Side by side
 * on a wide screen, the remove showing on hover or focus; on a phone the
 * description with its remove, the name under it. */
function FieldRowEditor({
  row,
  number,
  nameId,
  descriptionId,
  nameError,
  descriptionError,
  focus,
  openFocus,
  onRemove,
  onChange,
}: {
  row: FieldRow;
  number: number;
  nameId: string;
  descriptionId: string;
  nameError?: string;
  descriptionError?: string;
  focus: boolean;
  /** The drawer's Dialog focuses its description as it opens (Headless UI):
   * a new step's first row. */
  openFocus: boolean;
  onRemove: (() => void) | null;
  onChange: (row: FieldRow) => void;
}) {
  const key = rowKey(row);
  const savedAs = key && key !== row.name ? key : null;
  return (
    // Its cells stretch to the row, so the line between them runs its height.
    <li className={cn("group/row grid grid-cols-[minmax(0,1fr)_2.75rem]", ROW_GRID)}>
      {/* What to look for first, then what to call it: the order it's
          thought of in. */}
      <div className="min-w-0">
        <Textarea
          id={descriptionId}
          aria-label={`Field ${number} description`}
          autoFocus={focus}
          data-autofocus={openFocus || undefined}
          rows={1}
          maxLength={256}
          placeholder="What to look for in the post"
          value={row.description}
          invalid={Boolean(descriptionError)}
          className={cn(
            cell(Boolean(descriptionError)),
            "field-sizing-content min-h-9 resize-none max-sm:pb-0",
          )}
          onChange={(event) => onChange({ ...row, description: event.target.value })}
        />
        {descriptionError && (
          <p role="alert" className="px-3 pb-1.5 text-xs text-danger">
            {descriptionError}
          </p>
        )}
      </div>
      {/* On a phone right under its description, no line between (the rows'
          lines mark the fields); beside it from sm, a line between. */}
      <div className="col-span-2 row-start-2 min-w-0 sm:col-span-1 sm:col-start-2 sm:row-start-1 sm:border-l sm:border-hairline">
        <Input
          id={nameId}
          aria-label={`Field ${number} name`}
          aria-describedby={`${nameId}-note`}
          maxLength={64}
          // What goes in it, never a sample value: the name labels what's
          // found, it isn't something in the post.
          placeholder="What to call it"
          value={row.name}
          invalid={Boolean(nameError)}
          // Medium, so the keys stand out down the column.
          className={cn(cell(Boolean(nameError)), "font-medium placeholder:font-normal")}
          onChange={(event) => onChange({ ...row, name: event.target.value })}
        />
        <p id={`${nameId}-note`} className="px-3 pb-1.5 text-xs empty:hidden max-sm:-mt-1">
          {nameError ? (
            <span role="alert" className="text-danger">
              {nameError}
            </span>
          ) : savedAs ? (
            <span className="text-muted">
              Saved as <span className="font-mono text-[11px] text-foreground">{savedAs}</span>
            </span>
          ) : null}
        </p>
      </div>
      <div className="col-start-2 row-start-1 flex items-start justify-center sm:col-start-3 sm:pt-2">
        {onRemove && (
          <button
            type="button"
            aria-label={`Remove field ${number}`}
            onClick={onRemove}
            className={cn(REMOVE_ICON_BUTTON, "max-sm:-mt-1 sm:opacity-0 sm:group-hover/row:opacity-100 sm:focus-visible:opacity-100")}
          >
            <XMarkIcon aria-hidden className="size-4" />
          </button>
        )}
      </div>
    </li>
  );
}
