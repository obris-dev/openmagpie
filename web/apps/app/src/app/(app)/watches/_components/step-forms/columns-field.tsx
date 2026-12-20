"use client";

import { useState } from "react";
import { ChevronDownIcon } from "@heroicons/react/16/solid";
import { fieldErrors } from "@magpie/api-utils";
import {
  WatchActionKindSchema,
  type InputRef,
  type OpenBowerSignalColumn,
  type OpenBowerSignalWire,
  type StepInputsResponse,
} from "@magpie/schema";
import {
  Button,
  Highlight,
  SearchMenu,
  cn,
  fieldClasses,
  formatCount,
  matchesWords,
  searchGroups,
  type SearchMenuChoice,
} from "@magpie/ui";

import { savedEntryError } from "@/app/_lib/form-check";
import { ADD_ROW_BUTTON } from "@/app/_lib/icon-button";
import { LIST_FRAME, SECOND_CELL, cell, rowClass } from "@/app/_lib/row-list";
import { useListFocus } from "@/app/_lib/use-list-focus";
import { ColumnHeads, ListGroup, RemoveCell } from "@/app/(app)/_components/row-list";
import { REFRESHED, refreshSignalColumns } from "@/app/_lib/signal-refresh";
import { columnTypeLabel, footerOf } from "@/app/_lib/signal-columns";
import {
  BOWER_FIELD,
  BOWER_LIST_HEADING,
  DELIVERY_MAX_FIELDS,
  ITEM_FIELDS_HEADING,
  addedRows,
  columnSourcePath,
  goneColumns,
  inputGroups,
  sourceField,
  sourceLabel,
  sourceText,
  unfilledColumns,
  type ColumnFill,
} from "../../_lib/step-forms";
import { useStepInputs } from "../../_lib/use-step-inputs";
import type { StepPlace } from "./view";

/** What a row is, said once above the list. */
const ROW_HINT = "Each row is one of the signal's columns and what fills it.";

/** What a refused Refresh says when the server gave no words of its own. */
const COULD_NOT_REFRESH = "Couldn't read the signal's columns. Try again.";

/** The list's columns from `sm`: what fills the column, the column, and the
 * row's remove (written out whole, so Tailwind finds it). */
const ROW_GRID = "sm:grid-cols-[minmax(0,1fr)_minmax(0,10rem)_2rem]";

/** An OpenBower step's columns: a row per column of `signal` the step fills,
 * what fills it picked on the row (the post's fields, other steps' outputs).
 * "+ Add a column" lists the signal's columns not filled yet, with Add all;
 * an added Text column's From is preset when a field matches it by name (a
 * column of another type is picked by the person).
 * Refresh columns reads the signal's columns from OpenBower again
 * (`onRefreshed`); a row whose column the signal no longer has says so. */
export function ColumnsField({
  signal,
  rows,
  setRows,
  errors,
  idPrefix,
  watchId,
  place,
  onRefreshed,
  onGone,
}: {
  signal: OpenBowerSignalWire;
  rows: ColumnFill[];
  setRows: (rows: ColumnFill[]) => void;
  errors: Partial<Record<string, string>>;
  idPrefix: string;
  watchId: string;
  place: StepPlace;
  onRefreshed: (columns: OpenBowerSignalColumn[]) => void;
  /** Refresh found the signal deleted elsewhere. */
  onGone: () => void;
}) {
  const insertAt = place.insertAt ?? null;
  // This step's place: the steps ranked below it come before it.
  const before = place.insertAt ?? place.rank;
  const read = useStepInputs(watchId, WatchActionKindSchema.enum.bower, place.stepId ?? null);
  const inputs = read.status === "ok" ? read.inputs : null;
  const columns = signal.columns ?? [];
  const gone = goneColumns(columns, rows);
  const byKey = new Map(columns.map((column) => [column.key, column]));

  const id = (part: string) => `${idPrefix}-${part}`;
  // "+ Add a column" carries the list's own id: a Save with no rows moves
  // the focus there (the drawer focuses a required field by its id).
  const addId = id(BOWER_FIELD.COLUMNS);
  const { onRemoved } = useListFocus(addId);
  const [query, setQuery] = useState("");
  const [refreshing, setRefreshing] = useState(false);
  const [refreshed, setRefreshed] = useState({ said: "", failed: false });

  const unfilled = unfilledColumns(columns, rows);
  // The add menu's one group, headed by what it holds. The search matches a
  // column's own name only: the heading is about the signal, so its words
  // ("columns", the signal's name) would show every column.
  const heading = `Columns in ${signal.name} this step doesn't fill`;
  const choices: SearchMenuChoice<string>[] = unfilled
    .filter((column) => matchesWords(column.label, query))
    .map((column) => ({
      key: column.key,
      value: column.key,
      group: heading,
      content: (
        <span className="flex justify-between gap-3">
          {/* One box, so the bold match stays inside the name. */}
          <span>
            <Highlight text={column.label} query={query} />
          </span>
          <span className="text-muted">{columnTypeLabel(column.type)}</span>
        </span>
      ),
    }));

  function add(picked: OpenBowerSignalColumn[]) {
    setRows([...rows, ...addedRows(picked, inputs, before)]);
  }

  // Add all takes what the menu shows (what the search left), up to the room
  // the step has left.
  const room = DELIVERY_MAX_FIELDS - rows.length;
  const shown = choices.length;
  const addAll =
    shown <= room
      ? `Add all ${formatCount(shown)} ${shown === 1 ? "column" : "columns"}`
      : `Add ${formatCount(room)} (a step holds at most ${DELIVERY_MAX_FIELDS} columns)`;
  function addShown(keys: string[]) {
    add(keys.slice(0, room).flatMap((key) => (byKey.has(key) ? [byKey.get(key)!] : [])));
  }

  function remove(index: number) {
    setRows(rows.filter((_, at) => at !== index));
    onRemoved();
  }

  async function refresh() {
    if (refreshing) return;
    setRefreshed({ said: "", failed: false });
    setRefreshing(true);
    const done = await refreshSignalColumns(signal.id, columns);
    setRefreshing(false);
    if (!done) return;
    // Deleted elsewhere: the list is read again, and it's no longer there.
    if (done.status === REFRESHED.GONE) return onGone();
    if (done.status === REFRESHED.REFUSED) {
      // No URL box here: a refusal of the saved URL is said on this line too.
      const field = Object.values(fieldErrors(done.failure.body))[0];
      setRefreshed({ said: footerOf(done.failure, field || done.failure.message || COULD_NOT_REFRESH), failed: true });
      return;
    }
    setRefreshed({ said: done.said, failed: false });
    onRefreshed(done.columns);
  }

  const atMost = rows.length >= DELIVERY_MAX_FIELDS;
  return (
    <ListGroup
      id={id(`${BOWER_FIELD.COLUMNS}-heading`)}
      heading={BOWER_LIST_HEADING}
      // What a row is (DESIGN.md, "A list inside a step"), until a Refresh says what it found.
      hint={!refreshed.failed && refreshed.said ? refreshed.said : ROW_HINT}
      error={errors[BOWER_FIELD.COLUMNS] ?? (refreshed.failed ? refreshed.said : undefined)}
      action={
        <Button type="button" variant="outline" size="sm" onClick={() => void refresh()} aria-disabled={refreshing || undefined}>
          {refreshing ? "Refreshing…" : "Refresh columns"}
        </Button>
      }
    >
      {/* There from the start, so a screen reader reads what Refresh found. */}
      <p role="status" className="sr-only">
        {!refreshed.failed ? refreshed.said : ""}
      </p>
      <div className={LIST_FRAME}>
        {rows.length > 0 && (
          <>
            <ColumnHeads grid={ROW_GRID} first="From" second="Column" />
            <ul className="divide-y divide-hairline">
              {rows.map((row, index) => (
                <ColumnRowEditor
                  key={row.key}
                  row={row}
                  number={index + 1}
                  column={byKey.get(row.column) ?? null}
                  gone={gone.has(row.column) ? signal.name : null}
                  sourceId={id(columnSourcePath(index))}
                  sourceError={errors[columnSourcePath(index)] ?? savedEntryError(errors, BOWER_FIELD.COLUMNS, row.column)}
                  inputs={inputs}
                  unread={read.status === "error"}
                  onRetry={read.retry}
                  insertAt={insertAt}
                  onPick={(source) => setRows(rows.map((other, at) => (at === index ? { ...other, source } : other)))}
                  onRemove={() => remove(index)}
                />
              ))}
            </ul>
          </>
        )}
        <div className={cn(rows.length > 0 && "border-t border-hairline")}>
          {atMost ? (
            <p className="px-3 py-2 text-sm text-muted">At most {DELIVERY_MAX_FIELDS} columns</p>
          ) : (
            <SearchMenu<string>
              id={addId}
              label="Add a column"
              buttonClassName={ADD_ROW_BUTTON}
              placeholder="Search columns"
              query={query}
              onQueryChange={setQuery}
              choices={choices}
              onPick={(key) => add(columns.filter((column) => column.key === key))}
              groupActions={{ [heading]: { label: addAll, onSelect: addShown } }}
              noMatch={
                columns.length === 0
                  ? `${signal.name} has no columns`
                  : unfilled.length === 0
                    ? "Every column is in the list"
                    : "Nothing matches"
              }
            />
          )}
        </div>
      </div>
    </ListGroup>
  );
}

/** One row: what fills the column (picked here, from the post's fields and
 * other steps' outputs) and the column, its type under it. One the signal no
 * longer has shows its key struck through and says so; it still saves. */
function ColumnRowEditor({
  row,
  number,
  column,
  gone,
  sourceId,
  sourceError,
  inputs,
  unread,
  onRetry,
  insertAt,
  onPick,
  onRemove,
}: {
  row: ColumnFill;
  number: number;
  column: OpenBowerSignalColumn | null;
  /** The signal's name when it no longer has this row's column. */
  gone: string | null;
  sourceId: string;
  sourceError?: string;
  inputs: StepInputsResponse | null;
  /** What it can take couldn't be read (said in its menu, with Try again). */
  unread: boolean;
  onRetry: () => void;
  insertAt: number | null;
  onPick: (source: InputRef) => void;
  onRemove: () => void;
}) {
  const [query, setQuery] = useState("");
  const from = row.source === null ? null : sourceLabel(row.source, inputs, insertAt);
  const choices: SearchMenuChoice<InputRef>[] = inputs
    ? searchGroups(inputGroups(inputs, [], insertAt), query, sourceField).flatMap((group) =>
        group.items.map((source) => ({
          key: `${group.heading}:${sourceField(source)}`,
          value: source,
          group: group.heading,
          groupContent: <Highlight text={group.heading} query={query} />,
          content: <Highlight text={sourceField(source)} query={query} />,
        })),
      )
    : [];
  const name = column?.label ?? row.column;
  return (
    <li className={rowClass(ROW_GRID)}>
      <div className="min-w-0 px-1.5 py-1.5">
        <SearchMenu<InputRef>
          id={sourceId}
          label={`Column ${number}, ${name}, comes from`}
          invalid={Boolean(sourceError)}
          describedBy={sourceError ? `${sourceId}-note` : undefined}
          buttonClassName={fieldClasses(
            Boolean(sourceError),
            cell(Boolean(sourceError), "flex w-full items-center justify-between gap-2 text-left"),
          )}
          buttonContent={
            <>
              <span className="flex min-w-0 flex-col">
                <span className={cn("truncate", row.source === null && "text-muted")}>{sourceText(row.source)}</span>
                {/* Where it comes from: the post, or its step (none shown
                    while the steps are read, never the post by mistake). */}
                {from && (typeof row.source === "string" || from.step) && (
                  <span className="truncate text-xs text-muted">
                    {typeof row.source === "string" ? ITEM_FIELDS_HEADING : from.step}
                  </span>
                )}
              </span>
              <ChevronDownIcon aria-hidden className="size-4 shrink-0 text-muted" />
            </>
          }
          placeholder="Search fields"
          query={query}
          onQueryChange={setQuery}
          choices={choices}
          onPick={onPick}
          noMatch={
            !inputs ? (
              unread ? (
                // As the Log and Webhook lists say it (`InputMapField`).
                <span className="flex flex-wrap items-center gap-x-2">
                  Couldn&apos;t load the fields.
                  <button
                    type="button"
                    onClick={onRetry}
                    className="text-foreground underline underline-offset-2 hover:no-underline"
                  >
                    Try again
                  </button>
                </span>
              ) : (
                "Loading…"
              )
            ) : query.trim() ? (
              "Nothing matches"
            ) : (
              "No fields to pick yet"
            )
          }
        />
        {sourceError && (
          <p id={`${sourceId}-note`} role="alert" className="px-1.5 pt-1 text-xs text-danger">
            {sourceError}
          </p>
        )}
      </div>
      <div className={cn(SECOND_CELL, "px-3 py-2")}>
        <p className={cn("text-sm", gone ? "text-muted line-through" : "font-medium text-foreground")}>{name}</p>
        {column && <p className="text-xs text-muted">{columnTypeLabel(column.type)}</p>}
        {gone && <p className="text-xs text-danger">Not in {gone} anymore</p>}
      </div>
      <RemoveCell label={`Remove column ${number}, ${name}`} onRemove={onRemove} className="sm:pt-2" />
    </li>
  );
}
