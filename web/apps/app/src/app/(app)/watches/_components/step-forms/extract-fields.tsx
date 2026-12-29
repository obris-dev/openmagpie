"use client";

import { PlusIcon } from "@heroicons/react/16/solid";
import { AdvancedSettings, FormField, Textarea, cn } from "@magpie/ui";

import { ADD_ROW_BUTTON } from "@/app/_lib/icon-button";
import {
  EXTRACT_FIELD,
  EXTRACT_FORM,
  EXTRACT_INSTRUCTIONS_MAX,
  EXTRACT_MAX_FIELDS,
  FIELD_DESCRIPTION_MAX,
  ROW_PART,
  fieldRow,
  rowPath,
  type ExtractValues,
  type FieldRow,
} from "../../_lib/step-forms";
import { ModelField } from "./model-field";
import { ReadLinkedField } from "./read-linked-field";
import type { FieldsProps } from "./view";
import { LIST_FRAME, cell, rowClass } from "@/app/_lib/row-list";
import { useListFocus } from "@/app/_lib/use-list-focus";
import { ColumnHeads, ListGroup, RemoveCell } from "@/app/(app)/_components/row-list";
import { NameCell } from "./name-cell";

/** An extract's fields: the fields it pulls out (what to look for and what to
 * call it, one row each), the instructions for all of them and the model; whether it
 * reads linked pages, on by default, under Advanced. */
export function ExtractFields({ values, onChange, errors, idPrefix, autoFocus }: FieldsProps<ExtractValues>) {
  const id = (field: string) => `${idPrefix}-${field}`;
  // The row just added takes the focus (its description); after a remove,
  // "Add a field" does.
  const addId = id(`${EXTRACT_FIELD.FIELDS}-add`);
  const { added, onAdded, onRemoved } = useListFocus(addId);
  const rows = values.fields;
  const setRows = (fields: FieldRow[]) => onChange({ ...values, fields });
  const listError = errors[EXTRACT_FIELD.FIELDS];

  function add() {
    const row = fieldRow();
    onAdded(row.key);
    setRows([...rows, row]);
  }

  function remove(index: number) {
    setRows(rows.filter((_, at) => at !== index));
    onRemoved();
  }

  return (
    <div className="space-y-6">
      <ListGroup
        id={id(EXTRACT_FIELD.FIELDS)}
        heading="Fields"
        hint="Each field is one thing to find in a post: the description says what to look for, and the name is what the value found is saved as."
        error={listError}
      >
        {/* One list, like a table: the column names in its first row (on a
            wide screen; each box is named for a screen reader), a row per
            field, and adding one as its last row. */}
        <div className={LIST_FRAME}>
          <ColumnHeads grid={ROW_GRID} first="Description" second="Name" />
          <ul className="divide-y divide-hairline">
            {rows.map((row, index) => (
              <FieldRowEditor
                key={row.key}
                row={row}
                number={index + 1}
                nameId={id(rowPath(index, ROW_PART.NAME))}
                descriptionId={id(rowPath(index, ROW_PART.DESCRIPTION))}
                nameError={errors[rowPath(index, ROW_PART.NAME)] ?? errors[rowPath(index)]}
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
                id={addId}
                type="button"
                onClick={add}
                className={ADD_ROW_BUTTON}
              >
                <PlusIcon aria-hidden className="size-4" />
                Add a field
              </button>
            )}
          </div>
        </div>
      </ListGroup>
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
          maxLength={EXTRACT_INSTRUCTIONS_MAX}
          value={values.instructions}
          invalid={Boolean(errors[EXTRACT_FIELD.INSTRUCTIONS])}
          onChange={(event) => onChange({ ...values, instructions: event.target.value })}
        />
      </FormField>
      <ModelField
        id={id(EXTRACT_FIELD.ENGINE)}
        choice={{ connectionId: values.connectionId, model: values.model }}
        error={errors[EXTRACT_FIELD.ENGINE]}
        onChange={(choice) => onChange({ ...values, ...choice })}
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

/** The list's columns from `sm`: what to look for, what to call it, and the
 * row's remove (written out whole, so Tailwind finds it). */
const ROW_GRID = "sm:grid-cols-[minmax(0,1fr)_minmax(0,10rem)_2rem]";

/** One field: what to look for, one line that grows as it's written, and its
 * name, which the line under it says it's saved as when that differs (the
 * result key, GitHub's pattern: nothing changes as it's typed). Side by side
 * on a wide screen, the remove always shown (faint until hovered); on a
 * phone the description with its remove, the name under it. */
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
  return (
    // Its cells stretch to the row, so the line between them runs its height.
    <li className={rowClass(ROW_GRID)}>
      {/* What to look for first, then what to call it: the order it's
          thought of in. */}
      <div className="min-w-0">
        <Textarea
          id={descriptionId}
          aria-label={`Field ${number} description`}
          aria-describedby={descriptionError ? `${descriptionId}-error` : undefined}
          autoFocus={focus}
          data-autofocus={openFocus || undefined}
          rows={1}
          maxLength={FIELD_DESCRIPTION_MAX}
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
          <p id={`${descriptionId}-error`} role="alert" className="px-3 pb-1.5 text-xs text-danger">
            {descriptionError}
          </p>
        )}
      </div>
      {/* On a phone right under its description, no line between (the rows'
          lines mark the fields); beside it from sm, a line between. */}
      <NameCell
        row={row}
        number={number}
        nameId={nameId}
        error={nameError}
        onChange={(name) => onChange({ ...row, name })}
      />
      <RemoveCell label={`Remove field ${number}`} onRemove={onRemove} className="sm:pt-2" buttonClassName="max-sm:-mt-1" />
    </li>
  );
}
