"use client";

import { useState } from "react";
import type { InputRef, WatchActionKind } from "@magpie/schema";
import { Highlight, SearchMenu, searchGroups, type SearchMenuChoice } from "@magpie/ui";

import { ADD_ROW_BUTTON } from "@/app/_lib/icon-button";
import { savedEntryError } from "@/app/_lib/form-check";
import {
  DELIVERY_MAX_FIELDS,
  inputGroups,
  inputRow,
  mapRowPath,
  rowKey,
  sourceField,
  sourceLabel,
  type DeliveryMap,
  type InputRow,
} from "../../_lib/step-forms";
import { WHOLE_ITEM } from "../../_lib/steps";
import { useStepInputs } from "../../_lib/use-step-inputs";
import type { StepPlace } from "./view";
import { LIST_FRAME, rowClass } from "@/app/_lib/row-list";
import { useListFocus } from "@/app/_lib/use-list-focus";
import { ColumnHeads, ListGroup, RemoveCell } from "@/app/(app)/_components/row-list";
import { NameCell } from "./name-cell";

/** What a delivery step sends (Log's line, Webhook's body): a row per name
 * and where its value comes from, added from what the step can take (the
 * item's fields and other steps' outputs, a searchable menu). A new step
 * starts with the item's title and url. */
export function InputMapField({
  field,
  heading,
  hint,
  rows,
  setRows,
  errors,
  idPrefix,
  autoFocus,
  watchId,
  place,
  kind,
}: {
  /** The map's own name in the kind's settings (`fields`, OpenBower's
   * `columns`): its ids, its errors and its rows' paths hang off it. */
  field: DeliveryMap;
  heading: string;
  /** What a row's parts mean, said once above the list. */
  hint: string;
  rows: InputRow[];
  setRows: (rows: InputRow[]) => void;
  errors: Partial<Record<string, string>>;
  idPrefix: string;
  autoFocus: boolean;
  watchId: string;
  /** Which step this is: a saved one's own outputs are left out of what it
   * can take; a new one's place numbers the others. */
  place: StepPlace;
  kind: WatchActionKind;
}) {
  const insertAt = place.insertAt ?? null;
  const read = useStepInputs(watchId, kind, place.stepId ?? null);
  const inputs = read.status === "ok" ? read.inputs : null;

  const [query, setQuery] = useState("");
  const id = (part: string) => `${idPrefix}-${part}`;
  // The row just added takes the focus (its name); after a remove, "Add a
  // field" does.
  const addId = id(`${field}-add`);
  const { added, onAdded, onRemoved } = useListFocus(addId);
  const listError = errors[field];

  function add(source: InputRef) {
    const row = inputRow(source);
    onAdded(row.key);
    setRows([...rows, row]);
  }

  function remove(index: number) {
    setRows(rows.filter((_, at) => at !== index));
    onRemoved();
  }

  const choices: SearchMenuChoice<InputRef>[] = inputs
    ? searchGroups(inputGroups(inputs, rows, insertAt), query, sourceField).flatMap((group) =>
        group.items.map((source) => ({
          key: `${group.heading}:${sourceField(source)}`,
          value: source,
          group: group.heading,
          groupContent: <Highlight text={group.heading} query={query} />,
          content: <Highlight text={sourceField(source)} query={query} />,
        })),
      )
    : [];
  const noMatch =
    read.status === "loading" ? (
      "Loading…"
    ) : read.status === "error" ? (
      <span className="flex flex-wrap items-center gap-x-2">
        Couldn&apos;t load the fields.
        <button type="button" onClick={read.retry} className="text-foreground underline underline-offset-2 hover:no-underline">
          Try again
        </button>
      </span>
    ) : query.trim() ? (
      "Nothing matches"
    ) : inputGroups(read.inputs, [], insertAt).length === 0 ? (
      "No fields to add yet"
    ) : (
      "Every field is in the list"
    );

  return (
    <ListGroup id={id(field)} heading={heading} hint={hint} error={listError}>
      <div className={LIST_FRAME}>
        {rows.length > 0 ? (
          <>
            <ColumnHeads grid={ROW_GRID} first="From" second="Name" />
            <ul className="divide-y divide-hairline">
              {rows.map((row, index) => (
                <InputRowEditor
                  key={row.key}
                  row={row}
                  number={index + 1}
                  from={sourceLabel(row.source, inputs, insertAt)}
                  nameId={id(mapRowPath(field, index))}
                  nameError={errors[mapRowPath(field, index)] ?? savedEntryError(errors, field, rowKey(row))}
                  focus={row.key === added}
                  openFocus={autoFocus && index === 0}
                  onRemove={() => remove(index)}
                  onChange={(next) => setRows(rows.map((other, at) => (at === index ? next : other)))}
                />
              ))}
            </ul>
          </>
        ) : (
          <p className="px-3 py-2 text-sm text-muted">{WHOLE_ITEM}</p>
        )}
        <div className="border-t border-hairline">
          {rows.length >= DELIVERY_MAX_FIELDS ? (
            <p className="px-3 py-2 text-sm text-muted">At most {DELIVERY_MAX_FIELDS} fields</p>
          ) : (
            <SearchMenu<InputRef>
              id={addId}
              label="Add a field"
              buttonClassName={ADD_ROW_BUTTON}
              placeholder="Search fields"
              query={query}
              onQueryChange={setQuery}
              choices={choices}
              onPick={add}
              noMatch={noMatch}
            />
          )}
        </div>
      </div>
    </ListGroup>
  );
}

/** The list's columns from `sm`: where the value comes from, the name it's
 * written under, and the row's remove (written out whole, so Tailwind finds
 * it). */
const ROW_GRID = "sm:grid-cols-[minmax(0,1fr)_minmax(0,11rem)_2rem]";

/** One row: where its value comes from (the field, and the step for another
 * step's output) and the name it's written under, which the line under it
 * says it's saved as when that differs. Side by side on a wide screen; on a
 * phone "From …" over the name. */
function InputRowEditor({
  row,
  number,
  from,
  nameId,
  nameError,
  focus,
  openFocus,
  onRemove,
  onChange,
}: {
  row: InputRow;
  number: number;
  from: { field: string; step: string | null };
  nameId: string;
  nameError?: string;
  focus: boolean;
  openFocus: boolean;
  onRemove: () => void;
  onChange: (row: InputRow) => void;
}) {
  return (
    <li className={rowClass(ROW_GRID)}>
      {/* Wide: the field, its step under it, under the From column. On a
          phone, with no header: one muted line over the name. */}
      <div className="min-w-0 px-3 pt-2 sm:pb-2">
        <p className="hidden text-sm text-foreground sm:block">{from.field}</p>
        {from.step && <p className="hidden text-xs text-muted sm:block">{from.step}</p>}
        <p className="text-xs text-muted sm:hidden">
          From {from.field}
          {from.step && ` | ${from.step}`}
        </p>
        {/* What the name box and its × are about, for a screen reader (the
            lines above are seen, not tied to them). */}
        <span id={`${nameId}-from`} className="sr-only">
          From {from.field}
          {from.step && `, ${from.step}`}
        </span>
      </div>
      <NameCell
        row={row}
        number={number}
        nameId={nameId}
        error={nameError}
        describedBy={`${nameId}-from`}
        focus={focus}
        openFocus={openFocus}
        onChange={(name) => onChange({ ...row, name })}
      />
      <RemoveCell
        label={`Remove field ${number}`}
        describedBy={`${nameId}-from`}
        onRemove={onRemove}
        className="sm:pt-2"
        buttonClassName="max-sm:-mt-1"
      />
    </li>
  );
}
