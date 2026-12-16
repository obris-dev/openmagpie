"use client";

import { useState } from "react";
import { PlusIcon } from "@heroicons/react/16/solid";
import { WebhookMethodSchema, type WebhookMethod } from "@magpie/schema";
import { FormField, Input, Select, cn } from "@magpie/ui";

import { ADD_ROW_BUTTON } from "@/app/_lib/icon-button";
import {
  HEADER_PART,
  MASKED,
  SECRET_PATH,
  WEBHOOK_FIELD,
  headerPath,
  headerRow,
  isMaskedUrl,
  savedEntryError,
  secretError,
  type HeaderRow,
  type WebhookTarget,
} from "../../_lib/step-forms";
import { LIST_FRAME, SECOND_CELL, cell, rowClass } from "../../_lib/row-list";
import { useListFocus } from "../../_lib/use-list-focus";
import { ColumnHeads, ListGroup, RemoveCell } from "./row-list";
import { SavedOr } from "./saved-or";

const METHOD_OPTIONS: { value: WebhookMethod; label: string }[] = WebhookMethodSchema.options.map((value) => ({
  value,
  label: value,
}));

type TargetProps = {
  values: WebhookTarget;
  onChange: (values: WebhookTarget) => void;
  errors: Partial<Record<string, string>>;
  idPrefix: string;
  /** A new target: the URL takes the focus as the form opens. */
  autoFocus: boolean;
};

/** Where a webhook sends: its URL and Secret (each saved one masked, with
 * "Replace"). The method and other headers are `TargetAdvancedFields`. */
export function TargetFields({ values, onChange, errors, idPrefix, autoFocus }: TargetProps) {
  const id = (field: string) => `${idPrefix}-${field}`;
  // What came back for a saved target, read once as the form opens.
  const [saved] = useState(() => ({
    url: isMaskedUrl(values.url) ? values.url : null,
    secret: values.secret === MASKED ? MASKED : null,
  }));
  return (
    <>
      <FormField label="URL" htmlFor={id(WEBHOOK_FIELD.URL)} error={errors[WEBHOOK_FIELD.URL]}>
        <SavedOr
          id={id(WEBHOOK_FIELD.URL)}
          label="URL"
          saved={saved.url}
          shown={saved.url ?? ""}
          value={values.url}
          url
          openFocus={autoFocus}
          invalid={Boolean(errors[WEBHOOK_FIELD.URL])}
          onChange={(url) => onChange({ ...values, url })}
        />
      </FormField>
      <FormField
        label="Secret"
        optional
        htmlFor={id(SECRET_PATH)}
        hint={
          saved.secret !== null && !values.secret.trim()
            ? "Left empty, the saved secret is removed when you save."
            : "Sent in the Authorization header. A token on its own is sent as Bearer."
        }
        error={secretError(errors)}
      >
        <SavedOr
          id={id(SECRET_PATH)}
          label="Secret"
          saved={saved.secret}
          shown="Saved"
          value={values.secret}
          type="password"
          invalid={Boolean(secretError(errors))}
          onChange={(secret) => onChange({ ...values, secret })}
        />
      </FormField>
    </>
  );
}

/** The method and any other headers: Name | Value rows, a saved value
 * masked until replaced, "+ Add a header" as the last row. */
export function TargetAdvancedFields({ values, onChange, errors, idPrefix }: Omit<TargetProps, "autoFocus">) {
  const id = (field: string) => `${idPrefix}-${field}`;
  const rows = values.headers;
  const setRows = (headers: HeaderRow[]) => onChange({ ...values, headers });
  // The row just added takes the focus (its name); after a remove, "Add a
  // header" does.
  const addId = id(`${WEBHOOK_FIELD.HEADERS}-add`);
  const { added, onAdded, onRemoved } = useListFocus(addId);
  return (
    <div className="space-y-6">
      <FormField label="Method" htmlFor={id(WEBHOOK_FIELD.METHOD)} error={errors[WEBHOOK_FIELD.METHOD]}>
        <div className="w-36">
          <Select
            id={id(WEBHOOK_FIELD.METHOD)}
            label="Method"
            value={values.method}
            onChange={(method) => onChange({ ...values, method })}
            options={METHOD_OPTIONS}
          />
        </div>
      </FormField>
      <ListGroup id={id(WEBHOOK_FIELD.HEADERS)} heading="Headers" error={errors[WEBHOOK_FIELD.HEADERS]}>
        <div className={LIST_FRAME}>
          {rows.length > 0 && (
            <>
              <ColumnHeads grid={HEADER_GRID} first="Name" second="Value" />
              <ul className="divide-y divide-hairline">
                {rows.map((row, index) => {
                  const namePath = headerPath(index, HEADER_PART.NAME);
                  const valuePath = headerPath(index, HEADER_PART.VALUE);
                  return (
                    <HeaderRowEditor
                      key={row.key}
                      row={row}
                      number={index + 1}
                      nameId={id(namePath)}
                      valueId={id(valuePath)}
                      nameError={
                        errors[namePath] ??
                        savedEntryError(errors, WEBHOOK_FIELD.HEADERS, row.name.trim()) ??
                        (row.saved !== null ? savedEntryError(errors, WEBHOOK_FIELD.HEADERS, row.saved) : undefined)
                      }
                      valueError={errors[valuePath]}
                      focus={row.key === added}
                      onRemove={() => {
                        setRows(rows.filter((_, at) => at !== index));
                        onRemoved();
                      }}
                      onChange={(next) => setRows(rows.map((other, at) => (at === index ? next : other)))}
                    />
                  );
                })}
              </ul>
            </>
          )}
          <div className={cn(rows.length > 0 && "border-t border-hairline")}>
            <button
              id={addId}
              type="button"
              className={cn(ADD_ROW_BUTTON, rows.length === 0 && "rounded-t-sm")}
              onClick={() => {
                const row = headerRow();
                onAdded(row.key);
                setRows([...rows, row]);
              }}
            >
              <PlusIcon aria-hidden className="size-4" />
              Add a header
            </button>
          </div>
        </div>
      </ListGroup>
    </div>
  );
}

/** Name and value side by side from `sm`, then the row's remove (written out
 * whole, so Tailwind finds it). */
const HEADER_GRID = "sm:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_2rem]";

/** One header: its name, and its value (a saved one masked, with Replace).
 * Side by side on a wide screen under the list's Name | Value; on a phone
 * stacked, each with its own caption, since the column heads are hidden.
 * Each box's message sits under it, tied to it. */
function HeaderRowEditor({
  row,
  number,
  nameId,
  valueId,
  nameError,
  valueError,
  focus,
  onRemove,
  onChange,
}: {
  row: HeaderRow;
  number: number;
  nameId: string;
  valueId: string;
  nameError?: string;
  valueError?: string;
  focus: boolean;
  onRemove: () => void;
  onChange: (row: HeaderRow) => void;
}) {
  // A row with a saved name came back with its value masked (`targetOf`), so
  // that is what "Keep the saved one" puts back, whatever the box holds now.
  const saved = row.saved !== null ? MASKED : null;
  return (
    <li className={rowClass(HEADER_GRID)}>
      <div className="min-w-0">
        <span aria-hidden className="block px-3 pt-1.5 text-xs text-muted sm:hidden">
          Name
        </span>
        <Input
          id={nameId}
          aria-label={`Header ${number} name`}
          aria-describedby={nameError ? `${nameId}-error` : undefined}
          autoFocus={focus}
          placeholder="Header name"
          value={row.name}
          invalid={Boolean(nameError)}
          className={cell(Boolean(nameError), "font-mono")}
          onChange={(event) => onChange({ ...row, name: event.target.value })}
        />
        {nameError && (
          <p id={`${nameId}-error`} role="alert" className="px-3 pb-1.5 text-xs text-danger">
            {nameError}
          </p>
        )}
      </div>
      {/* On a phone right under the name, no line between (the rows' lines
          mark the headers); its caption says which box it is. */}
      <div className={SECOND_CELL}>
        <span aria-hidden className="block px-3 pt-1.5 text-xs text-muted sm:hidden">
          Value
        </span>
        <SavedOr
          id={valueId}
          label={`header ${number}'s value`}
          boxLabel={`Header ${number} value`}
          saved={saved}
          shown="Saved"
          value={row.value}
          inList
          invalid={Boolean(valueError)}
          describedBy={valueError ? `${valueId}-error` : undefined}
          placeholder="What to send"
          onChange={(value) => onChange({ ...row, value })}
        />
        {valueError && (
          <p id={`${valueId}-error`} role="alert" className="px-3 pb-1.5 text-xs text-danger">
            {valueError}
          </p>
        )}
      </div>
      <RemoveCell label={`Remove header ${number}`} onRemove={onRemove} className="sm:pt-2" />
    </li>
  );
}
