"use client";

import { useState } from "react";
import { ChevronDownIcon } from "@heroicons/react/16/solid";
import { RESULT, openbowerSignalActions } from "@magpie/api-utils";
import {
  WatchActionKindSchema,
  type InputRef,
  type OpenBowerSignalColumn,
  type OpenBowerSignalWire,
  type StepInputsResponse,
} from "@magpie/schema";
import { Button, Highlight, SearchMenu, cn, fieldClasses, searchGroups, type SearchMenuChoice } from "@magpie/ui";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { savedEntryError } from "@/app/_lib/form-check";
import { ADD_ROW_BUTTON } from "@/app/_lib/icon-button";
import { LIST_FRAME, SECOND_CELL, cell, rowClass } from "@/app/_lib/row-list";
import { useListFocus } from "@/app/_lib/use-list-focus";
import { ColumnHeads, ListGroup, RemoveCell } from "@/app/(app)/_components/row-list";
import {
  COLUMNS_HINT,
  columnTypeLabel,
  refreshOutcome,
  signalRefusalOf,
} from "@/app/(app)/settings/openbower/_lib/signal-form";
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
  type ColumnRow,
} from "../../_lib/step-forms";
import { useStepInputs } from "../../_lib/use-step-inputs";
import type { StepPlace } from "./view";

/** The list's columns from `sm`: what fills the column, the column, and the
 * row's remove (written out whole, so Tailwind finds it). */
const ROW_GRID = "sm:grid-cols-[minmax(0,1fr)_minmax(0,10rem)_2rem]";

/** An OpenBower step's columns: a row per column of `signal` the step fills,
 * what fills it picked on the row (the post's fields, other steps' outputs).
 * "+ Add a column" lists the signal's columns not filled yet, with Add all;
 * each added row's From is preset when a field matches the column by name.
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
}: {
  signal: OpenBowerSignalWire;
  rows: ColumnRow[];
  setRows: (rows: ColumnRow[]) => void;
  errors: Partial<Record<string, string>>;
  idPrefix: string;
  watchId: string;
  place: StepPlace;
  onRefreshed: (columns: OpenBowerSignalColumn[]) => void;
}) {
  const insertAt = place.insertAt ?? null;
  const read = useStepInputs(watchId, WatchActionKindSchema.enum.bower, place.stepId ?? null);
  const inputs = read.status === "ok" ? read.inputs : null;
  const columns = signal.columns ?? [];
  const gone = goneColumns(columns, rows);
  const byKey = new Map(columns.map((column) => [column.key, column]));

  const id = (part: string) => `${idPrefix}-${part}`;
  const addId = id(`${BOWER_FIELD.COLUMNS}-add`);
  const { onRemoved } = useListFocus(addId);
  const [query, setQuery] = useState("");
  const [refreshing, setRefreshing] = useState(false);
  const [refreshed, setRefreshed] = useState({ said: "", failed: false });

  const unfilled = unfilledColumns(columns, rows);
  // The add menu's one group, headed by what it holds (its Add all beside it).
  const heading = `Columns in ${signal.name} this step doesn't fill`;
  const choices: SearchMenuChoice<string>[] = searchGroups([{ heading, items: unfilled }], query, (column) => column.label)
    .flatMap((group) =>
      group.items.map((column) => ({
        key: column.key,
        value: column.key,
        group: heading,
        content: (
          <span className="flex justify-between gap-3">
            <Highlight text={column.label} query={query} />
            <span className="text-muted">{columnTypeLabel(column.type)}</span>
          </span>
        ),
      })),
    );

  function add(picked: OpenBowerSignalColumn[]) {
    setRows([...rows, ...addedRows(picked, inputs)]);
  }

  function remove(index: number) {
    setRows(rows.filter((_, at) => at !== index));
    onRemoved();
  }

  async function refresh() {
    if (refreshing) return;
    setRefreshed({ said: "", failed: false });
    setRefreshing(true);
    const res = await openbowerSignalActions.refresh(signal.id);
    setRefreshing(false);
    if (redirectIfUnauthenticated(res)) return;
    if (res.status !== RESULT.OK) {
      const split = signalRefusalOf(res);
      setRefreshed({ said: split.footer || Object.values(split.fields)[0] || res.message, failed: true });
      return;
    }
    const now = res.data.columns ?? [];
    setRefreshed({ said: refreshOutcome(columns, now), failed: false });
    onRefreshed(now);
  }

  const atMost = rows.length >= DELIVERY_MAX_FIELDS;
  return (
    <ListGroup
      id={id(BOWER_FIELD.COLUMNS)}
      heading={BOWER_LIST_HEADING}
      hint={!refreshed.failed && refreshed.said ? refreshed.said : COLUMNS_HINT}
      error={errors[BOWER_FIELD.COLUMNS] ?? (refreshed.failed ? refreshed.said : undefined)}
      action={
        <Button type="button" variant="outline" size="sm" onClick={() => void refresh()} aria-disabled={refreshing || undefined}>
          {refreshing ? "Refreshing…" : "Refresh columns"}
        </Button>
      }
    >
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
              groupActions={{ [heading]: { label: "Add all", onSelect: () => add(unfilled) } }}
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
  insertAt,
  onPick,
  onRemove,
}: {
  row: ColumnRow;
  number: number;
  column: OpenBowerSignalColumn | null;
  /** The signal's name when it no longer has this row's column. */
  gone: string | null;
  sourceId: string;
  sourceError?: string;
  inputs: StepInputsResponse | null;
  /** What it can take couldn't be read (said in its menu). */
  unread: boolean;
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
          buttonClassName={fieldClasses(
            Boolean(sourceError),
            cell(Boolean(sourceError), "flex w-full items-center justify-between gap-2 text-left"),
          )}
          buttonContent={
            <>
              <span className="flex min-w-0 flex-col">
                <span className={cn("truncate", row.source === null && "text-muted")}>{sourceText(row.source)}</span>
                {from && (
                  <span className="truncate text-xs text-muted">{from.step ?? ITEM_FIELDS_HEADING}</span>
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
          noMatch={!inputs ? (unread ? "Couldn't load the fields." : "Loading…") : query.trim() ? "Nothing matches" : "No fields to pick yet"}
        />
        {sourceError && (
          <p role="alert" className="px-1.5 pt-1 text-xs text-danger">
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
