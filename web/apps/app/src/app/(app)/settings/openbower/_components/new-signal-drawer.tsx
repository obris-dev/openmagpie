"use client";

import { useState, type FormEvent } from "react";
import { PlusIcon } from "@heroicons/react/16/solid";
import { RESULT, fieldErrors, openbowerSignalActions } from "@magpie/api-utils";
import {
  Button,
  Drawer,
  FormActions,
  FormField,
  Input,
  MetaLine,
  Select,
  cn,
  fieldMessageId,
  useNotification,
} from "@magpie/ui";

import { ColumnHeads, ListGroup, RemoveCell } from "@/app/(app)/_components/row-list";
import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { announceSignalSaved } from "@/app/_lib/signal-channel";
import { withoutEdited } from "@/app/_lib/form-check";
import { REQUIRED } from "@/app/_lib/form-copy";
import { ADD_ROW_BUTTON } from "@/app/_lib/icon-button";
import { LIST_FRAME, SECOND_CELL, cell, rowClass } from "@/app/_lib/row-list";
import { useListFocus } from "@/app/_lib/use-list-focus";
import { OPENBOWER_AREA, SETTINGS_TITLE } from "../../_lib/settings-areas";
import {
  COLUMNS_MAX,
  COLUMN_TYPE_OPTIONS,
  NEW_SIGNAL_FIELD,
  checkNewSignalForm,
  columnLabelPath,
  columnRow,
  connectionRefusalOf,
  createFooterOf,
  newSignalFormOf,
  newSignalWriteOf,
  splitNewSignalRefusal,
  type ColumnRow,
  type NewSignalValues,
} from "../_lib/new-signal-form";
import { SIGNAL_NAME_MAX } from "../_lib/signal-form";

const FORM_ID = "openbower-new-signal";
const id = (field: string) => `${FORM_ID}-${field}`;
const COLUMN_LABEL_MAX = 255;
/** The list's columns from `sm`: the column's name, its type, and the row's
 * remove (written out whole, so Tailwind finds it). */
const ROW_GRID = "sm:grid-cols-[minmax(0,1fr)_minmax(0,10rem)_2rem]";

/** New signal: a name and its columns (Column | Type, a row each, in order),
 * made in OpenBower with the account's connection by Create signal, then
 * saved here. A refusal goes under the box it's about (a name taken, a
 * column); a connection that can't be used, or OpenBower not answering
 * (the signal may have been made: check before trying again), in the
 * footer. Mount it only while it's wanted, so each opening starts fresh. */
export function NewSignalDrawer({
  open,
  onClose,
  afterLeave,
  onSaved,
  onConnectionChanged,
}: {
  open: boolean;
  onClose: () => void;
  afterLeave: () => void;
  onSaved: () => void;
  /** The server found the account's connection missing or unusable: the
   * page reads it again (the drawer stays open, what was typed kept). */
  onConnectionChanged: () => void;
}) {
  const [values, setValues] = useState<NewSignalValues>(newSignalFormOf);
  const [serverErrors, setServerErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState("");
  const [tried, setTried] = useState(false);
  const [saving, setSaving] = useState(false);
  const notify = useNotification();
  const addId = id("columns-add");
  const { added, onAdded, onRemoved } = useListFocus(addId);

  const formCheck = checkNewSignalForm(values);
  const errors: Record<string, string> = {
    ...(tried ? Object.fromEntries(formCheck.required.map((field) => [field, REQUIRED])) : {}),
    // A column named twice, as it's typed (as a webhook's problems are).
    ...(formCheck.problems as Record<string, string>),
    ...serverErrors,
  };

  function change(next: NewSignalValues, edited: string[], { listChanged = false } = {}) {
    setValues(next);
    setServerErrors((current) => {
      const kept = withoutEdited(current, edited);
      // The list's own message ("two named alike") goes with any change to
      // it; the other rows keep theirs (`withoutEdited` on "columns" would
      // take every row's).
      if (listChanged) delete kept[NEW_SIGNAL_FIELD.COLUMNS];
      return kept;
    });
    setFormError("");
  }

  function setRows(columns: ColumnRow[], edited: string[]) {
    change({ ...values, columns }, edited, { listChanged: true });
  }

  function add() {
    const row = columnRow();
    onAdded(row.key);
    setRows([...values.columns, row], []);
  }

  function remove(index: number) {
    setRows(
      values.columns.filter((_, at) => at !== index),
      // The rows after it move up: their messages no longer fit.
      [NEW_SIGNAL_FIELD.COLUMNS],
    );
    onRemoved();
  }

  async function save(event: FormEvent) {
    event.preventDefault();
    setFormError("");
    const first = formCheck.required[0] ?? Object.keys(formCheck.problems)[0];
    if (first) {
      setTried(true);
      document.getElementById(id(first))?.focus();
      return;
    }
    setSaving(true);
    const res = await openbowerSignalActions.create(newSignalWriteOf(values));
    setSaving(false);
    if (redirectIfUnauthenticated(res)) return;
    if (res.status !== RESULT.OK) {
      // No usable connection: said in the footer, and the page reads the
      // connection again (its status line, New signal off when it's gone).
      const needsConnection = connectionRefusalOf(res);
      if (needsConnection) {
        setServerErrors({});
        setFormError(needsConnection);
        onConnectionChanged();
        return;
      }
      const split = splitNewSignalRefusal(fieldErrors(res.body), createFooterOf(res, res.message));
      setServerErrors(split.fields);
      setFormError(split.footer);
      return;
    }
    // The list showing it is the confirmation; a name taken meanwhile was
    // saved as the next free one, said so the person knows which it is.
    const typed = newSignalWriteOf(values).name;
    if (res.data.name !== typed) {
      notify({ title: `Saved as ${res.data.name}`, body: `Another signal took ${typed} meanwhile.` });
    }
    if (res.data.id) announceSignalSaved({ id: res.data.id, created: true });
    onSaved();
    onClose();
  }

  const nameError = errors[NEW_SIGNAL_FIELD.NAME];
  const note = formError ? (
    <p role="alert" className="text-danger">
      {formError}
    </p>
  ) : undefined;

  return (
    <Drawer
      open={open}
      onClose={saving ? () => {} : onClose}
      afterLeave={afterLeave}
      width="lg"
      above={
        <MetaLine
          className="text-sm text-muted"
          items={[
            { key: "settings", content: SETTINGS_TITLE },
            { key: "area", content: OPENBOWER_AREA.name },
          ]}
        />
      }
      title="New signal"
      footer={
        <FormActions note={note}>
          <Button type="button" variant="outline" onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          <Button type="submit" form={FORM_ID} loading={saving}>
            {saving ? "Creating…" : "Create signal"}
          </Button>
        </FormActions>
      }
    >
      <form id={FORM_ID} onSubmit={(event) => void save(event)} noValidate>
        {/* Off while saving: what's sent was read when it was pressed. */}
        <fieldset disabled={saving} className="min-w-0 space-y-6">
          <FormField
            label="Name"
            htmlFor={id(NEW_SIGNAL_FIELD.NAME)}
            error={nameError}
            hint="Its name in OpenBower too."
          >
            <Input
              id={id(NEW_SIGNAL_FIELD.NAME)}
              value={values.name}
              maxLength={SIGNAL_NAME_MAX}
              data-autofocus
              invalid={Boolean(nameError)}
              // Its hint, or its error in the hint's place: the same message id.
              aria-describedby={fieldMessageId(id(NEW_SIGNAL_FIELD.NAME))}
              onChange={(event) => change({ ...values, name: event.target.value }, [NEW_SIGNAL_FIELD.NAME])}
            />
          </FormField>
          <ListGroup
            id={id(NEW_SIGNAL_FIELD.COLUMNS)}
            heading="Columns"
            hint="What each row holds, in this order."
            error={errors[NEW_SIGNAL_FIELD.COLUMNS]}
          >
            {/* One list, like a table: the column names in its first row (on
                a wide screen), a row per column, and adding one as its last
                row. */}
            <div className={LIST_FRAME}>
              <ColumnHeads grid={ROW_GRID} first="Column" second="Type" />
              <ul className="divide-y divide-hairline">
                {values.columns.map((row, index) => (
                  <ColumnRowEditor
                    key={row.key}
                    row={row}
                    number={index + 1}
                    labelId={id(columnLabelPath(index))}
                    error={errors[columnLabelPath(index)]}
                    focus={row.key === added}
                    // A signal needs a column: the only row has no remove.
                    onRemove={values.columns.length > 1 ? () => remove(index) : null}
                    onChange={(next) =>
                      setRows(
                        values.columns.map((other, at) => (at === index ? next : other)),
                        [columnLabelPath(index)],
                      )
                    }
                  />
                ))}
              </ul>
              <div className="border-t border-hairline">
                {values.columns.length >= COLUMNS_MAX ? (
                  <p className="px-3 py-2 text-sm text-muted">At most {COLUMNS_MAX} columns</p>
                ) : (
                  <button id={addId} type="button" onClick={add} className={ADD_ROW_BUTTON}>
                    <PlusIcon aria-hidden className="size-4" />
                    Add a column
                  </button>
                )}
              </div>
            </div>
          </ListGroup>
        </fieldset>
      </form>
    </Drawer>
  );
}

/** One column: its name, then its type, side by side on a wide screen; on a
 * phone the name with its remove, the type under it. */
function ColumnRowEditor({
  row,
  number,
  labelId,
  error,
  focus,
  onRemove,
  onChange,
}: {
  row: ColumnRow;
  number: number;
  labelId: string;
  error?: string;
  focus: boolean;
  onRemove: (() => void) | null;
  onChange: (row: ColumnRow) => void;
}) {
  return (
    <li className={rowClass(ROW_GRID)}>
      <div className="min-w-0">
        <Input
          id={labelId}
          aria-label={`Column ${number} name`}
          aria-describedby={error ? `${labelId}-error` : undefined}
          autoFocus={focus}
          maxLength={COLUMN_LABEL_MAX}
          // What goes in it, never a sample value.
          placeholder="Column name"
          value={row.label}
          invalid={Boolean(error)}
          className={cell(Boolean(error))}
          onChange={(event) => onChange({ ...row, label: event.target.value })}
        />
        {error && (
          <p id={`${labelId}-error`} role="alert" className="px-3 pb-1.5 text-xs text-danger">
            {error}
          </p>
        )}
      </div>
      <div className={cn(SECOND_CELL, "px-3 py-2 max-sm:pt-0")}>
        <Select
          label={`Column ${number} type`}
          variant="inline"
          value={row.type}
          options={COLUMN_TYPE_OPTIONS}
          onChange={(type) => onChange({ ...row, type })}
        />
      </div>
      <RemoveCell
        label={`Remove column ${number}`}
        onRemove={onRemove}
        className="sm:pt-2"
        buttonClassName="max-sm:-mt-1"
      />
    </li>
  );
}
