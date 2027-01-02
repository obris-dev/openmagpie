"use client";

import { useState } from "react";
import type { InputRef, WatchActionKind } from "@magpie/schema";
import { Highlight, SearchMenu, searchGroups, type SearchMenuChoice } from "@magpie/ui";

import { ADD_ROW_BUTTON } from "@/app/_lib/icon-button";
import {
  ROW_SHAPE,
  deliveryRowPath,
  inputGroups,
  inputRow,
  rowErrorOf,
  sourceField,
  sourceLabel,
  type InputRow,
  type InputRowsSpec,
} from "../../_lib/step-forms";
import { STEP_INPUTS_READ, STEP_INPUTS_UNREAD, inputsPlace, useStepInputs } from "../../_lib/use-step-inputs";
import { ReadFailed } from "../../../_components/read-failed";
import type { StepPlace } from "./view";
import { LIST_FRAME, rowClass } from "@/app/_lib/row-list";
import { useListFocus } from "@/app/_lib/use-list-focus";
import { ColumnHeads, ListGroup, RemoveCell } from "@/app/(app)/_components/row-list";
import { NameCell } from "./name-cell";

/** What a delivery step sends (Log's line, Webhook's body, a Slack card's
 * lines): a row per name and where its value comes from, added from what
 * the step can take (the item's fields and other steps' outputs, a
 * searchable menu). A new step starts with the item's title and url. Its
 * kind's rows (`spec`, handed whole) say how they're kept (a map keyed by
 * each name made a key, or a list labelled as typed), how many it takes,
 * what none sends and what a row is called. */
export function InputRowsField({
  spec,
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
  /** The kind's rows: their name in its settings (its ids, errors and
   * rows' paths hang off it), heading, shape, bound and words. */
  spec: InputRowsSpec;
  /** What a row's parts mean, said once above the list. */
  hint: string;
  rows: InputRow[];
  setRows: (rows: InputRow[]) => void;
  errors: Partial<Record<string, string>>;
  idPrefix: string;
  autoFocus: boolean;
  watchId: string;
  /** Which step this is: what it can take is read for its place (only the
   * steps above it give values). */
  place: StepPlace;
  kind: WatchActionKind;
}) {
  const { field, heading, max, empty, words } = spec;
  const insertAt = place.insertAt ?? null;
  const read = useStepInputs(watchId, kind, inputsPlace(place));
  const inputs = read.status === STEP_INPUTS_READ.OK ? read.inputs : null;

  const [query, setQuery] = useState("");
  const id = (part: string) => `${idPrefix}-${part}`;
  // The row just added takes the focus (its name); after a remove, "Add a
  // <row>" does.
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
    read.status === STEP_INPUTS_READ.LOADING ? (
      "Loading…"
    ) : read.status === STEP_INPUTS_READ.ERROR ? (
      <ReadFailed words={STEP_INPUTS_UNREAD} onRetry={read.retry} />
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
            <ColumnHeads grid={ROW_GRID} first="From" second={words.second} />
            <ul className="divide-y divide-hairline">
              {rows.map((row, index) => (
                <InputRowEditor
                  key={row.key}
                  row={row}
                  number={index + 1}
                  from={sourceLabel(row.source, inputs, insertAt)}
                  nameId={id(deliveryRowPath(spec, index))}
                  nameError={rowErrorOf(errors, spec, index, row)}
                  keyed={spec.shape === ROW_SHAPE.MAP}
                  one={words.one}
                  focus={row.key === added}
                  openFocus={autoFocus && index === 0}
                  onRemove={() => remove(index)}
                  onChange={(next) => setRows(rows.map((other, at) => (at === index ? next : other)))}
                />
              ))}
            </ul>
          </>
        ) : (
          <p className="px-3 py-2 text-sm text-muted">{empty}</p>
        )}
        <div className="border-t border-hairline">
          {rows.length >= max ? (
            <p className="px-3 py-2 text-sm text-muted">
              At most {max} {words.many}
            </p>
          ) : (
            <SearchMenu<InputRef>
              id={addId}
              label={`Add a ${words.one}`}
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
  keyed,
  one,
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
  keyed: boolean;
  /** What a row is called ("field", "line"). */
  one: string;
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
        keyed={keyed}
        label={`${one[0]!.toUpperCase()}${one.slice(1)} ${number} ${keyed ? "name" : "label"}`}
        describedBy={`${nameId}-from`}
        focus={focus}
        openFocus={openFocus}
        onChange={(name) => onChange({ ...row, name })}
      />
      <RemoveCell
        label={`Remove ${one} ${number}`}
        describedBy={`${nameId}-from`}
        onRemove={onRemove}
        className="sm:pt-2"
        buttonClassName="max-sm:-mt-1"
      />
    </li>
  );
}
