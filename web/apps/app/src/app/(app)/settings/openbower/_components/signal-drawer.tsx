"use client";

import { useState, type FormEvent } from "react";
import { FAILURE, RESULT, openbowerSignalActions } from "@magpie/api-utils";
import type { OpenBowerSignalColumn, OpenBowerSignalWire } from "@magpie/schema";
import { Button, Drawer, FormActions, FormField, Input, MetaLine, cn, fieldMessageId } from "@magpie/ui";

import { ListGroup } from "@/app/(app)/_components/row-list";
import { LIST_FRAME } from "@/app/_lib/row-list";
import { SavedOr } from "@/app/(app)/_components/saved-or";
import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { announceSignalSaved } from "@/app/_lib/signal-channel";
import { withoutEdited } from "@/app/_lib/form-check";
import { REQUIRED } from "@/app/_lib/form-copy";
import { UsedByTabs, useUsedByTabs } from "../../_components/used-by";
import { OPENBOWER_AREA, SETTINGS_TITLE } from "../../_lib/settings-areas";
import { SIGNAL_RESOURCE } from "../_lib/signal-resource";
import {
  COLUMNS_HINT,
  NO_COLUMNS,
  SIGNAL_FIELD,
  SIGNAL_NAME_MAX,
  checkSignalForm,
  columnTypeLabel,
  editedSignalFields,
  refreshOutcome,
  signalEditOf,
  signalRefusalOf,
  signalFormOf,
  signalWriteOf,
  type SignalFormValues,
} from "../_lib/signal-form";

const FORM_ID = "openbower-signal";
const id = (field: string) => `${FORM_ID}-${field}`;
const URL_HINT = "In OpenBower, open the signal's Webhook tab and copy its URL.";

/** A saved signal's drawer. Without `signal` it imports one: its webhook URL
 * and a name, then Import signal, which reads its columns from OpenBower as it
 * saves (a URL that isn't a signal's is refused under its box). With one it
 * edits it: rename, a new URL (Replace, for the same signal), and Refresh
 * columns, on a Settings tab beside its Used by. A refusal goes under the box it's about; anything else in the
 * footer, OpenBower not answering (the server's 502) as "OpenBower didn't
 * answer". Mount it only while it's wanted, so each opening starts fresh. */
export function SignalDrawer({
  open,
  onClose,
  afterLeave,
  signal,
  onSaved,
  onGone,
}: {
  open: boolean;
  onClose: () => void;
  afterLeave: () => void;
  signal?: OpenBowerSignalWire;
  onSaved: () => void;
  /** The signal was deleted elsewhere (a save, a refresh or its Used by found it gone):
   * the list closes this and says so, never an error no retry can fix. */
  onGone: () => void;
}) {
  const [values, setValues] = useState<SignalFormValues>(() => signalFormOf(signal));
  const [serverErrors, setServerErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState("");
  const [tried, setTried] = useState(false);
  const [saving, setSaving] = useState(false);
  // An edit's columns, as saved and refreshed.
  const [columns, setColumns] = useState<OpenBowerSignalColumn[]>(signal?.columns ?? []);
  const [reading, setReading] = useState(false);
  // What the last Refresh columns found: a line beside it, or its failure.
  const [refreshed, setRefreshed] = useState({ said: "", failed: false });
  // An edit's Used by tab, and which tab shows.
  const tabs = useUsedByTabs(SIGNAL_RESOURCE, signal?.id ?? null, open, onGone);

  const formCheck = checkSignalForm(values);
  const errors: Record<string, string> = {
    ...(tried ? Object.fromEntries(formCheck.required.map((field) => [field, REQUIRED])) : {}),
    ...serverErrors,
  };

  function change(next: SignalFormValues) {
    const edited = editedSignalFields(values, next);
    setValues(next);
    setServerErrors((current) => withoutEdited(current, edited));
    setFormError("");
  }

  /** A refusal: each setting's message under its box; anything else in the
   * footer, OpenBower not answering said as such. */
  function refused(failure: { body?: unknown; message: string; httpStatus?: number }) {
    const split = signalRefusalOf(failure);
    setServerErrors(split.fields);
    setFormError(split.footer);
  }

  async function save(event: FormEvent) {
    event.preventDefault();
    setFormError("");
    const first = formCheck.required[0];
    if (first) {
      setTried(true);
      document.getElementById(id(first))?.focus();
      return;
    }
    const edit = signal ? signalEditOf(values, signal) : null;
    if (signal && !edit) {
      onClose();
      return;
    }
    setSaving(true);
    const res =
      signal && edit
        ? await openbowerSignalActions.update(signal.id, edit)
        : await openbowerSignalActions.importSignal(signalWriteOf(values));
    setSaving(false);
    if (redirectIfUnauthenticated(res)) return;
    if (res.status !== RESULT.OK) {
      if (signal && res.reason === FAILURE.MISSING) return onGone();
      refused(res);
      return;
    }
    // The list showing it is the confirmation; an OpenBower step's Send to in
    // another tab picks a new one, or shows a changed one.
    if (res.data.id) announceSignalSaved({ id: res.data.id, created: !signal });
    onSaved();
    onClose();
  }

  /** Its columns read again: what it found said beside the button. A
   * refusal about the saved URL (it stopped working) goes under the URL,
   * beside Replace; any other failure in the Columns group's own line,
   * cleared by the next try. */
  async function refresh() {
    if (!signal || reading) return;
    setRefreshed({ said: "", failed: false });
    setReading(true);
    const res = await openbowerSignalActions.refresh(signal.id);
    setReading(false);
    if (redirectIfUnauthenticated(res)) return;
    if (res.status !== RESULT.OK) {
      if (res.reason === FAILURE.MISSING) return onGone();
      const split = signalRefusalOf(res);
      setServerErrors(split.fields);
      setRefreshed({ said: split.footer, failed: Boolean(split.footer) });
      return;
    }
    const now = res.data.columns ?? [];
    setRefreshed({ said: refreshOutcome(columns, now), failed: false });
    setColumns(now);
    announceSignalSaved({ id: signal.id, created: false });
    onSaved();
  }

  const busy = saving || reading;
  const nameError = errors[SIGNAL_FIELD.NAME];
  const urlError = errors[SIGNAL_FIELD.URL];
  const note = formError ? (
    <p role="alert" className="text-danger">
      {formError}
    </p>
  ) : undefined;

  const form = (
    <form id={FORM_ID} onSubmit={(event) => void save(event)} noValidate>
      {/* Off while saving: what's sent was read when it was pressed. */}
      <fieldset disabled={saving} className="min-w-0 space-y-6">
        <FormField label="Webhook URL" htmlFor={id(SIGNAL_FIELD.URL)} error={urlError} hint={URL_HINT}>
          <SavedOr
            id={id(SIGNAL_FIELD.URL)}
            label="webhook URL"
            saved={signal ? signal.webhook_url : null}
            shown={signal?.webhook_url ?? ""}
            url
            value={values.webhookUrl}
            invalid={Boolean(urlError)}
            describedBy={fieldMessageId(id(SIGNAL_FIELD.URL))}
            openFocus={!signal}
            onChange={(webhookUrl) => change({ ...values, webhookUrl })}
          />
        </FormField>
        <FormField label="Name" htmlFor={id(SIGNAL_FIELD.NAME)} error={nameError}>
          <Input
            id={id(SIGNAL_FIELD.NAME)}
            value={values.name}
            maxLength={SIGNAL_NAME_MAX}
            invalid={Boolean(nameError)}
            aria-describedby={nameError ? fieldMessageId(id(SIGNAL_FIELD.NAME)) : undefined}
            onChange={(event) => change({ ...values, name: event.target.value })}
          />
        </FormField>
        {signal && (
          <Columns columns={columns} reading={reading} refreshed={refreshed} onRefresh={() => void refresh()} />
        )}
      </fieldset>
    </form>
  );

  return (
    <Drawer
      open={open}
      onClose={busy ? () => {} : onClose}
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
      title={signal ? signal.name : "Import signal"}
      // Save is the settings' own: Used by is read only.
      footer={
        !tabs.onSettings ? undefined : (
        <FormActions note={note}>
          <Button type="button" variant="outline" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button type="submit" form={FORM_ID} loading={saving} disabled={reading}>
            {signal ? (saving ? "Saving…" : "Save changes") : saving ? "Importing…" : "Import signal"}
          </Button>
        </FormActions>
        )
      }
    >
      <UsedByTabs
        kind={SIGNAL_RESOURCE}
        id={signal?.id ?? null}
        label={signal?.name ?? ""}
        form={form}
        busy={busy}
        tabs={tabs}
      />
    </Drawer>
  );
}

/** The saved signal's columns as OpenBower lists them, read-only (a column
 * is added or renamed in OpenBower), with Refresh columns. */
function Columns({
  columns,
  reading,
  refreshed,
  onRefresh,
}: {
  columns: OpenBowerSignalColumn[];
  reading: boolean;
  refreshed: { said: string; failed: boolean };
  onRefresh: () => void;
}) {
  return (
    <ListGroup
      id={`${FORM_ID}-columns`}
      heading="Columns"
      // What the last refresh found takes the hint's place, a failure the error's.
      hint={!refreshed.failed && refreshed.said ? refreshed.said : COLUMNS_HINT}
      error={refreshed.failed ? refreshed.said : undefined}
      action={
        // Never switched off: a keyboard user keeps their place while it
        // reads (a press then is ignored, `aria-disabled` says so).
        <Button type="button" variant="outline" size="sm" onClick={onRefresh} aria-disabled={reading || undefined}>
          {reading ? "Refreshing…" : "Refresh columns"}
        </Button>
      }
    >
      {/* There from the start, so a screen reader reads what it found. */}
      <p role="status" className="sr-only">
        {!refreshed.failed ? refreshed.said : ""}
      </p>
      {columns.length === 0 ? (
        <p className="text-sm text-muted">{NO_COLUMNS}</p>
      ) : (
        // A list inside a form, read-only: framed as every other (as a
        // webhook's Used by), a row per column, its type beside it.
        <ul className={cn(LIST_FRAME, "divide-y divide-hairline text-sm")}>
          {columns.map((column) => (
            <li key={column.key} className="flex items-baseline justify-between gap-3 px-3 py-2">
              <span className="min-w-0 truncate">{column.label}</span>
              <span className="shrink-0 text-muted">{columnTypeLabel(column.type)}</span>
            </li>
          ))}
        </ul>
      )}
    </ListGroup>
  );
}
