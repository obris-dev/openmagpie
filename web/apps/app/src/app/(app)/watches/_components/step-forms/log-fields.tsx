"use client";

import { useEffect, useState } from "react";
import { XMarkIcon } from "@heroicons/react/16/solid";
import { DeliveryCadenceSchema, type DeliveryCadence, type InputRef } from "@magpie/schema";
import {
  AdvancedSettings,
  FormField,
  Highlight,
  Input,
  SearchMenu,
  Select,
  cn,
  searchGroups,
  type SearchMenuChoice,
} from "@magpie/ui";

import { ADD_ROW_BUTTON, REMOVE_ICON_BUTTON } from "@/app/_lib/icon-button";
import { INTERVAL_UNIT, type IntervalUnit } from "@/app/_lib/interval";
import {
  FIELD_NAME_MAX,
  LOG_FIELD,
  LOG_FORM,
  LOG_MAX_FIELDS,
  inputGroups,
  inputRow,
  logRowPath,
  rowKey,
  savedRowError,
  sourceField,
  sourceLabel,
  type InputRow,
  type LogValues,
} from "../../_lib/step-forms";
import { CADENCE_LABEL } from "../../_lib/steps";
import { useStepInputs } from "../../_lib/use-step-inputs";
import type { FieldsProps } from "./view";

const DELIVERY_OPTIONS: { value: DeliveryCadence; label: string }[] = DeliveryCadenceSchema.options.map((value) => ({
  value,
  label: CADENCE_LABEL[value],
}));

const UNIT_OPTIONS: { value: IntervalUnit; label: string }[] = [
  { value: INTERVAL_UNIT.MINUTES, label: "minutes" },
  { value: INTERVAL_UNIT.HOURS, label: "hours" },
  { value: INTERVAL_UNIT.DAYS, label: "days" },
];

/** A log step's fields: what it logs (a row per name in its line and where
 * the value comes from, added from what the step can take), its cadence, and
 * its prefix under Advanced. A new step starts with the post's title and url;
 * anything else, another step's output among them, is added from the menu. */
export function LogFields({ values, onChange, errors, idPrefix, autoFocus, watchId, insertAt }: FieldsProps<LogValues>) {
  const read = useStepInputs(watchId, "log");
  const inputs = read.status === "ok" ? read.inputs : null;

  const [query, setQuery] = useState("");
  // The row just added, whose name takes the focus as it appears.
  const [added, setAdded] = useState<string | null>(null);
  // Bumped by a remove: its × goes with the row, so the focus moves to "Add
  // a field" once it's drawn.
  const [removed, setRemoved] = useState(0);
  const addId = `${idPrefix}-${LOG_FIELD.FIELDS}-add`;
  useEffect(() => {
    if (removed) document.getElementById(addId)?.focus();
  }, [removed, addId]);
  const id = (field: string) => `${idPrefix}-${field}`;
  const rows = values.rows;
  const setRows = (next: InputRow[]) => onChange({ ...values, rows: next });
  const listError = errors[LOG_FIELD.FIELDS];

  function add(source: InputRef) {
    const row = inputRow(source);
    setAdded(row.key);
    setRows([...rows, row]);
  }

  function remove(index: number) {
    setRows(rows.filter((_, at) => at !== index));
    setRemoved((count) => count + 1);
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
    <div className="space-y-6">
      <div
        role="group"
        aria-labelledby={id(LOG_FIELD.FIELDS)}
        aria-describedby={id(`${LOG_FIELD.FIELDS}-note`)}
        className="space-y-1.5"
      >
        <p id={id(LOG_FIELD.FIELDS)} className="text-sm font-medium text-foreground">
          What it logs
        </p>
        {listError ? (
          <p id={id(`${LOG_FIELD.FIELDS}-note`)} role="alert" className="text-xs text-danger">
            {listError}
          </p>
        ) : (
          <p id={id(`${LOG_FIELD.FIELDS}-note`)} className="text-xs text-muted">
            Each row is a name in the log line and where its value comes from. With no rows, the whole post is
            logged.
          </p>
        )}
        {/* Not overflow-hidden, which would clip its boxes' focus rings. */}
        <div className="rounded-sm border border-hairline bg-surface">
          {rows.length > 0 ? (
            <>
              <div
                aria-hidden
                className={cn(ROW_GRID, "hidden rounded-t-sm border-b border-hairline bg-wash text-xs text-muted sm:grid")}
              >
                <span className="px-3 py-1.5">From</span>
                <span className="border-l border-hairline px-3 py-1.5">Name</span>
              </div>
              <ul className="divide-y divide-hairline">
                {rows.map((row, index) => (
                  <InputRowEditor
                    key={row.key}
                    row={row}
                    number={index + 1}
                    from={sourceLabel(row.source, inputs, insertAt)}
                    nameId={id(logRowPath(index))}
                    nameError={errors[logRowPath(index)] ?? savedRowError(errors, rowKey(row))}
                    focus={row.key === added}
                    openFocus={autoFocus && index === 0}
                    onRemove={() => remove(index)}
                    onChange={(next) => setRows(rows.map((other, at) => (at === index ? next : other)))}
                  />
                ))}
              </ul>
            </>
          ) : (
            <p className="px-3 py-2 text-sm text-muted">The whole post</p>
          )}
          <div className="border-t border-hairline">
            {rows.length >= LOG_MAX_FIELDS ? (
              <p className="px-3 py-2 text-sm text-muted">At most {LOG_MAX_FIELDS} fields</p>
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
      </div>
      <FormField label="Delivery" htmlFor={id(LOG_FIELD.DELIVERY)} error={errors[LOG_FIELD.DELIVERY]}>
        <Select
          id={id(LOG_FIELD.DELIVERY)}
          label="Delivery"
          value={values.delivery}
          onChange={(delivery) => onChange({ ...values, delivery })}
          options={DELIVERY_OPTIONS}
        />
      </FormField>
      {values.delivery === DeliveryCadenceSchema.enum.digest && (
        <FormField label="Every" htmlFor={id(LOG_FIELD.EVERY)} error={errors[LOG_FIELD.EVERY]}>
          <div className="flex gap-2">
            <Input
              id={id(LOG_FIELD.EVERY)}
              inputMode="decimal"
              className="w-24"
              value={values.every.amount}
              invalid={Boolean(errors[LOG_FIELD.EVERY])}
              onChange={(event) => onChange({ ...values, every: { ...values.every, amount: event.target.value } })}
            />
            <div className="w-36">
              <Select
                label="Unit"
                value={values.every.unit}
                onChange={(unit) => onChange({ ...values, every: { ...values.every, unit } })}
                options={UNIT_OPTIONS}
              />
            </div>
          </div>
        </FormField>
      )}
      <AdvancedSettings changed={LOG_FORM.changed(values)} open={Boolean(errors[LOG_FIELD.PREFIX])}>
        <FormField
          label="Prefix"
          htmlFor={id(LOG_FIELD.PREFIX)}
          hint="Starts every line this step writes."
          error={errors[LOG_FIELD.PREFIX]}
        >
          <Input
            id={id(LOG_FIELD.PREFIX)}
            value={values.prefix}
            invalid={Boolean(errors[LOG_FIELD.PREFIX])}
            onChange={(event) => onChange({ ...values, prefix: event.target.value })}
          />
        </FormField>
      </AdvancedSettings>
    </div>
  );
}

/** The list's columns from `sm`: where the value comes from, the name it's
 * written under, and the row's remove (written out whole, so Tailwind finds
 * it). */
const ROW_GRID = "sm:grid-cols-[minmax(0,1fr)_minmax(0,11rem)_2rem]";

/** A box inside the list: no frame of its own, the focus ring drawn inside
 * it, and a red one when it's wrong. */
const cell = (invalid: boolean) => cn("rounded-none bg-transparent", !invalid && "ring-0");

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
  const key = rowKey(row);
  const savedAs = key && key !== row.name ? key : null;
  return (
    <li className={cn("grid grid-cols-[minmax(0,1fr)_2.75rem]", ROW_GRID)}>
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
      <div className="col-span-2 row-start-2 min-w-0 sm:col-span-1 sm:col-start-2 sm:row-start-1 sm:border-l sm:border-hairline">
        <Input
          id={nameId}
          aria-label={`Field ${number} name`}
          aria-describedby={`${nameId}-from ${nameId}-note`}
          autoFocus={focus}
          data-autofocus={openFocus || undefined}
          maxLength={FIELD_NAME_MAX}
          placeholder="What to call it"
          value={row.name}
          invalid={Boolean(nameError)}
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
              Saved as <span className="font-mono text-xs text-foreground">{savedAs}</span>
            </span>
          ) : null}
        </p>
      </div>
      <div className="col-start-2 row-start-1 flex items-start justify-center sm:col-start-3 sm:pt-2">
        <button
          type="button"
          aria-label={`Remove field ${number}`}
          aria-describedby={`${nameId}-from`}
          onClick={onRemove}
          className={cn(REMOVE_ICON_BUTTON, "max-sm:-mt-1")}
        >
          <XMarkIcon aria-hidden className="size-4" />
        </button>
      </div>
    </li>
  );
}
