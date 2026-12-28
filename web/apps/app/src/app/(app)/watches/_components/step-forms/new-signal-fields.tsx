"use client";

import { useEffect, useEffectEvent, useState } from "react";
import { watchActions, webRoutes } from "@magpie/api-utils";
import {
  ConnectionKindSchema,
  ConnectionProblemSchema,
  WatchActionKindSchema,
  type InputRef,
  type StepInputsResponse,
} from "@magpie/schema";
import {
  Button,
  FormField,
  Highlight,
  Input,
  SearchMenu,
  Skeleton,
  cn,
  searchGroups,
  type SearchMenuChoice,
} from "@magpie/ui";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { ADD_ROW_BUTTON } from "@/app/_lib/icon-button";
import { LIST_FRAME, SECOND_CELL, cell, rowClass } from "@/app/_lib/row-list";
import { onConnectionChanged } from "@/app/_lib/connection-channel";
import { columnTypeLabel } from "@/app/_lib/signal-columns";
import { SLOW_READ_MS } from "@/app/_lib/slow-read";
import { useListFocus } from "@/app/_lib/use-list-focus";
import { ColumnHeads, ListGroup, RemoveCell } from "@/app/(app)/_components/row-list";
import { OutboundLink } from "../../../_components/outbound-link";
import {
  BOWER_LIST_HEADING,
  COLUMNS_FULL,
  CONNECT_OUTCOME,
  DELIVERY_MAX_FIELDS,
  ITEM_FIELDS_HEADING,
  NEW_COLUMN_NAME_MAX,
  NEW_SIGNAL_NAME_MAX,
  NEW_SIGNAL_START,
  NOT_CONNECTED,
  NOT_READ,
  STEP_SIGNAL_FIELD,
  addAllColumns,
  connectOutcome,
  connectPlace,
  notReadWords,
  inputGroups,
  newColumnPath,
  sourceField,
  sourceLabel,
  readyAgain,
  startingWrite,
  withColumns,
  withConnectionProblem,
  type NewColumn,
  type NewSignal,
} from "../../_lib/step-forms";
import { STEP_INPUTS_READ, STEP_INPUTS_UNREAD, inputsPlace, useStepInputs } from "../../_lib/use-step-inputs";
import { ReadFailed } from "../../../_components/read-failed";
import type { StepPlace } from "./view";

/** The list's columns from `sm`: what fills the column, its name and type,
 * and the row's remove (written out whole, so Tailwind finds it). */
const ROW_GRID = "sm:grid-cols-[minmax(0,1fr)_minmax(0,14rem)_2rem]";

/** A new signal made from the step when it's saved: its starting columns
 * read from the server first (a dry run of the connect: the earlier steps'
 * outputs, then the post's title and url, and the name it would be saved
 * as), then its name and columns, each column's name editable, what fills it
 * fixed, its type the server's. While they're read, or can't be had (OpenBower
 * not connected, a failed read), one line stands for them. Not connected, it
 * checks again (the same dry run, which checks the connection) when its tab is
 * shown again, when another tab says the connection changed, or on Check
 * again: once it can, the name and columns come back as they were typed, or,
 * never read, as the server starts them. The step deleted elsewhere (its read
 * refused for the step it names) is `onGone`'s. */
export function NewSignalFields({
  signal,
  onChange,
  onGone,
  errors,
  idPrefix,
  watchId,
  place,
}: {
  signal: NewSignal;
  onChange: (signal: NewSignal) => void;
  onGone: () => void;
  errors: Partial<Record<string, string>>;
  idPrefix: string;
  watchId: string;
  place: StepPlace;
}) {
  const id = (part: string) => `${idPrefix}-${part}`;
  const started = useEffectEvent((next: NewSignal) => onChange(next));
  const gone = useEffectEvent(() => onGone());
  const read = useEffectEvent(() =>
    watchActions.connectBower(watchId, { ...startingWrite(), ...connectPlace(place) }, { dryRun: true }),
  );
  useEffect(() => {
    if (signal.start !== NEW_SIGNAL_START.LOADING) return;
    // Another choice in Send to unmounts this: its answer is then dropped.
    let dropped = false;
    void (async () => {
      const res = await read();
      if (dropped || redirectIfUnauthenticated(res)) return;
      const outcome = connectOutcome(res);
      if (outcome.kind === CONNECT_OUTCOME.STARTING) return started(readyAgain(signal, outcome.answer));
      if (outcome.kind === CONNECT_OUTCOME.GONE) return gone();
      if (outcome.kind === CONNECT_OUTCOME.NOT_CONNECTED) {
        const unconnected = withConnectionProblem(signal, outcome.failure);
        if (unconnected) return started(unconnected);
      }
      started({ ...signal, start: NEW_SIGNAL_START.FAILED, said: notReadWords(outcome) });
    })();
    return () => {
      dropped = true;
    };
  }, [signal]);

  // Read again: Retry after a failed read, Check again, or (not connected)
  // when the connection may have changed.
  function readAgain() {
    onChange({ ...signal, start: NEW_SIGNAL_START.LOADING, problem: undefined, said: undefined });
  }
  const checkAgain = useEffectEvent(readAgain);
  useEffect(() => {
    if (signal.start !== NEW_SIGNAL_START.NOT_CONNECTED) return;
    const shown = () => {
      if (document.visibilityState === "visible") checkAgain();
    };
    document.addEventListener("visibilitychange", shown);
    const stop = onConnectionChanged(({ kind }) => {
      if (kind === ConnectionKindSchema.enum.openbower) checkAgain();
    });
    return () => {
      document.removeEventListener("visibilitychange", shown);
      stop();
    };
  }, [signal.start]);

  const [slow, setSlow] = useState(false);
  useEffect(() => {
    if (signal.start !== NEW_SIGNAL_START.LOADING) return;
    const timer = setTimeout(() => setSlow(true), SLOW_READ_MS);
    return () => {
      clearTimeout(timer);
      // Each read waits its own moment before the skeleton.
      setSlow(false);
    };
  }, [signal.start]);

  if (signal.start === NEW_SIGNAL_START.LOADING) {
    // Nothing to see for a quick read, then a skeleton (DESIGN.md, Loading).
    // A Save meanwhile moves the focus here, where the read is said.
    return (
      <div id={id(STEP_SIGNAL_FIELD.LINE)} tabIndex={-1} className="space-y-2 outline-none" role="status">
        <span className="sr-only">Reading the signal&apos;s starting columns…</span>
        {slow && (
          <>
            <Skeleton className="h-9 w-full" />
            <Skeleton className="h-24 w-full" />
          </>
        )}
      </div>
    );
  }
  if (signal.start !== NEW_SIGNAL_START.READY) {
    // Save moves the focus here (the drawer focuses a required field by its id).
    const flagged = Boolean(errors[STEP_SIGNAL_FIELD.LINE]);
    return (
      <div
        id={id(STEP_SIGNAL_FIELD.LINE)}
        tabIndex={-1}
        className={cn(
          "flex flex-wrap items-center justify-between gap-3 rounded-sm border bg-surface px-3 py-3 text-sm outline-none",
          flagged ? "border-danger" : "border-hairline",
        )}
      >
        {signal.start === NEW_SIGNAL_START.NOT_CONNECTED ? (
          // Not connected: Connect. Connected with a key OpenBower stopped
          // taking: the server's words, and Manage (the Settings page's own
          // button for it). Either way Check again, which it also does on its own.
          <>
            <p className="flex flex-wrap items-center gap-x-2">
              <span className={flagged ? "text-danger" : "text-foreground"}>{signal.said ?? NOT_CONNECTED}</span>
              <span aria-hidden className="text-muted">
                |
              </span>
              <OutboundLink href={webRoutes.settingsOpenBower} className="text-accent">
                {signal.problem === ConnectionProblemSchema.enum.connection_reconnect ? "Manage" : "Connect"}
              </OutboundLink>
            </p>
            <Button type="button" variant="outline" size="sm" onClick={readAgain}>
              Check again
            </Button>
          </>
        ) : (
          <>
            <p role="alert" className="text-danger">
              {signal.said ?? NOT_READ}
            </p>
            <Button type="button" variant="outline" size="sm" onClick={readAgain}>
              Retry
            </Button>
          </>
        )}
      </div>
    );
  }
  return (
    <>
      <FormField label="Signal name" htmlFor={id(STEP_SIGNAL_FIELD.NAME)} error={errors[STEP_SIGNAL_FIELD.NAME]}>
        <Input
          id={id(STEP_SIGNAL_FIELD.NAME)}
          maxLength={NEW_SIGNAL_NAME_MAX}
          value={signal.name}
          invalid={Boolean(errors[STEP_SIGNAL_FIELD.NAME])}
          onChange={(event) => onChange({ ...signal, name: event.target.value })}
        />
      </FormField>
      <NewSignalColumns signal={signal} onChange={onChange} errors={errors} idPrefix={idPrefix} watchId={watchId} place={place} />
    </>
  );
}

/** The new signal's columns: a row per column, what fills it (the post's
 * field or another step's output, fixed) beside its name (editable) and
 * type. "+ Add a column" lists the rest of what the step can send, grouped
 * as the From pickers are, with Add all in each group. */
function NewSignalColumns({
  signal,
  onChange,
  errors,
  idPrefix,
  watchId,
  place,
}: {
  signal: NewSignal;
  onChange: (signal: NewSignal) => void;
  errors: Partial<Record<string, string>>;
  idPrefix: string;
  watchId: string;
  place: StepPlace;
}) {
  const insertAt = place.insertAt ?? null;
  const read = useStepInputs(watchId, WatchActionKindSchema.enum.bower, inputsPlace(place));
  const inputs: StepInputsResponse | null = read.status === STEP_INPUTS_READ.OK ? read.inputs : null;
  const id = (part: string) => `${idPrefix}-${part}`;
  // "+ Add a column" carries the list's own id: a Save with no columns moves
  // the focus there (the drawer focuses a required field by its id).
  const addId = id(STEP_SIGNAL_FIELD.COLUMNS);
  const { added, onAdded, onRemoved } = useListFocus(addId);
  const [query, setQuery] = useState("");
  const columns = signal.columns;
  const room = DELIVERY_MAX_FIELDS - columns.length;

  const groups = inputs ? searchGroups(inputGroups(inputs, columns, insertAt), query, sourceField) : [];
  const choices: SearchMenuChoice<InputRef>[] = groups.flatMap((group) =>
    group.items.map((source) => ({
      key: `${group.heading}:${sourceField(source)}`,
      value: source,
      group: group.heading,
      groupContent: <Highlight text={group.heading} query={query} />,
      content: <Highlight text={sourceField(source)} query={query} />,
    })),
  );
  const groupActions = Object.fromEntries(
    groups.map((group) => {
      const shown = group.items.length;
      return [
        group.heading,
        {
          label: addAllColumns(shown, room),
          onSelect: (picked: InputRef[]) => add(picked.slice(0, room)),
        },
      ];
    }),
  );

  function add(sources: InputRef[]) {
    const next = withColumns(signal, sources, inputs);
    const first = next.columns[columns.length];
    if (first) onAdded(first.key);
    onChange(next);
  }

  function remove(index: number) {
    onChange({ ...signal, columns: columns.filter((_, at) => at !== index) });
    onRemoved();
  }

  return (
    <ListGroup id={id(`${STEP_SIGNAL_FIELD.COLUMNS}-heading`)} heading={BOWER_LIST_HEADING} error={errors[STEP_SIGNAL_FIELD.COLUMNS]}>
      <div className={LIST_FRAME}>
        {columns.length > 0 && (
          <>
            <ColumnHeads grid={ROW_GRID} first="From" second="Column" />
            <ul className="divide-y divide-hairline">
              {columns.map((column, index) => (
                <NewColumnEditor
                  key={column.key}
                  column={column}
                  number={index + 1}
                  from={sourceLabel(column.source, inputs, insertAt)}
                  nameId={id(newColumnPath(index))}
                  nameError={errors[newColumnPath(index)]}
                  focus={column.key === added}
                  onChange={(label) =>
                    onChange({ ...signal, columns: columns.map((other, at) => (at === index ? { ...other, label } : other)) })
                  }
                  onRemove={() => remove(index)}
                />
              ))}
            </ul>
          </>
        )}
        <div className={cn(columns.length > 0 && "border-t border-hairline")}>
          {room <= 0 ? (
            <p className="px-3 py-2 text-sm text-muted">{COLUMNS_FULL}</p>
          ) : (
            <SearchMenu<InputRef>
              id={addId}
              label="Add a column"
              buttonClassName={ADD_ROW_BUTTON}
              placeholder="Search fields"
              query={query}
              onQueryChange={setQuery}
              choices={choices}
              onPick={(source) => add([source])}
              groupActions={groupActions}
              noMatch={
                read.status === STEP_INPUTS_READ.LOADING ? (
                  "Loading…"
                ) : read.status === STEP_INPUTS_READ.ERROR ? (
                  <ReadFailed words={STEP_INPUTS_UNREAD} onRetry={read.retry} />
                ) : query.trim() ? (
                  "Nothing matches"
                ) : (
                  "Every field is in the list"
                )
              }
            />
          )}
        </div>
      </div>
    </ListGroup>
  );
}

/** One column: what fills it (the field, and the step for another step's
 * output) and its name, its type beside it. Side by side on a wide screen;
 * on a phone "From …" over the name. */
function NewColumnEditor({
  column,
  number,
  from,
  nameId,
  nameError,
  focus,
  onChange,
  onRemove,
}: {
  column: NewColumn;
  number: number;
  from: { field: string; step: string | null };
  nameId: string;
  nameError?: string;
  focus: boolean;
  onChange: (label: string) => void;
  onRemove: () => void;
}) {
  const step = typeof column.source === "string" ? ITEM_FIELDS_HEADING : from.step;
  return (
    <li className={rowClass(ROW_GRID)}>
      <div className="min-w-0 px-3 pt-2 sm:pb-2">
        <p className="hidden text-sm text-foreground sm:block">{from.field}</p>
        {step && <p className="hidden text-xs text-muted sm:block">{step}</p>}
        <p className="text-xs text-muted sm:hidden">
          From {from.field}
          {step && ` | ${step}`}
        </p>
        <span id={`${nameId}-from`} className="sr-only">
          From {from.field}
          {step && `, ${step}`}
        </span>
      </div>
      <div className={SECOND_CELL}>
        <div className="flex items-center gap-2 pr-3">
          <Input
            id={nameId}
            aria-label={`Column ${number} name`}
            aria-describedby={`${nameId}-from ${nameId}-type ${nameId}-note`}
            autoFocus={focus}
            maxLength={NEW_COLUMN_NAME_MAX}
            placeholder="Column name"
            value={column.label}
            invalid={Boolean(nameError)}
            className={cell(Boolean(nameError), "min-w-0 flex-1 font-medium")}
            onChange={(event) => onChange(event.target.value)}
          />
          <span id={`${nameId}-type`} className="shrink-0 text-xs text-muted">
            {columnTypeLabel(column.type)}
          </span>
        </div>
        <p id={`${nameId}-note`} className="px-3 pb-1.5 text-xs empty:hidden">
          {nameError && (
            <span role="alert" className="text-danger">
              {nameError}
            </span>
          )}
        </p>
      </div>
      <RemoveCell
        label={`Remove column ${number}`}
        describedBy={`${nameId}-from`}
        onRemove={onRemove}
        className="sm:pt-2"
        buttonClassName="max-sm:-mt-1"
      />
    </li>
  );
}
