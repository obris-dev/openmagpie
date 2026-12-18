"use client";

import { useState, type FormEvent } from "react";
import { RESULT, connectionActions, fieldErrors } from "@magpie/api-utils";
import type { ConnectionCheckResponse, ConnectionWire } from "@magpie/schema";
import {
  Button,
  Drawer,
  FormActions,
  FormField,
  MetaLine,
  UrlInput,
  fieldMessageId,
} from "@magpie/ui";

import { OutboundLink } from "@/app/(app)/_components/outbound-link";
import { ResultLine } from "@/app/(app)/_components/result-line";
import { SavedOr } from "@/app/(app)/_components/saved-or";
import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { withoutEdited } from "@/app/_lib/form-check";
import { REQUIRED } from "@/app/_lib/form-copy";
import { MASKED } from "@/app/_lib/masked";
import { OPENBOWER_AREA, SETTINGS_TITLE } from "../../_lib/settings-areas";
import { announceConnectionChanged } from "@/app/_lib/connection-channel";
import {
  OPENBOWER_FIELD,
  OPENBOWER_KIND,
  checkConnectionForm,
  connectionFormOf,
  connectionSettingsOf,
  editedConnectionFields,
  splitConnectionRefusal,
  staleOf,
  type ConnectionFormValues,
  type Stale,
} from "../_lib/connection-form";

const FORM_ID = "openbower-connection";
/** What OpenBower is, for someone who doesn't run one yet (a new tab). */
const ABOUT_OPENBOWER = "https://github.com/obris-dev/openbower#readme";
const id = (field: string) => `${FORM_ID}-${field}`;

/** Connect OpenBower (no `connection`) or Manage it: its address and an API
 * key, checked with OpenBower before it's saved (a refusal under the field
 * it's about). Managing shows the key saved, with Replace; "Check key"
 * asks OpenBower without saving; Disconnect asks first, outside the drawer.
 * `connection` is the one it opened on, kept while it's open. When a save or
 * a check finds it out of date (disconnected, or connected, elsewhere), it
 * says so through `onStale` instead of a refusal no retry can fix. Mount it
 * only while it's wanted, so each opening starts fresh. */
export function ConnectionDrawer({
  open,
  onClose,
  afterLeave,
  connection,
  onSaved,
  onDisconnect,
  onStale,
}: {
  open: boolean;
  onClose: () => void;
  afterLeave: () => void;
  connection: ConnectionWire | null;
  onSaved: () => void;
  onDisconnect: () => void;
  onStale: (stale: Stale) => void;
}) {
  const [values, setValues] = useState<ConnectionFormValues>(() => connectionFormOf(connection));
  const [serverErrors, setServerErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState("");
  const [tried, setTried] = useState(false);
  const [saving, setSaving] = useState(false);
  const [checking, setChecking] = useState(false);
  const [checked, setChecked] = useState<ConnectionCheckResponse | null>(null);

  const formCheck = checkConnectionForm(values);
  const errors: Record<string, string> = {
    ...(tried ? Object.fromEntries(formCheck.required.map((field) => [field, REQUIRED])) : {}),
    ...serverErrors,
  };

  function change(next: ConnectionFormValues) {
    const edited = editedConnectionFields(values, next);
    setValues(next);
    setServerErrors((current) => withoutEdited(current, edited));
    setFormError("");
    setChecked(null);
  }

  /** A refusal: each setting's message under its box, anything else
   * (changed meanwhile, a throttle) in the footer. */
  function refused(body: unknown, message: string) {
    const split = splitConnectionRefusal(fieldErrors(body), message);
    setServerErrors(split.fields);
    setFormError(split.footer);
  }

  function ready(): boolean {
    const first = formCheck.required[0];
    if (!first) return true;
    setTried(true);
    document.getElementById(id(first))?.focus();
    return false;
  }

  async function save(event: FormEvent) {
    event.preventDefault();
    setFormError("");
    if (!ready()) return;
    setSaving(true);
    const write = { kind: OPENBOWER_KIND, settings: connectionSettingsOf(values) } as const;
    const res = connection
      ? await connectionActions.update(connection.id, write)
      : await connectionActions.create(write);
    setSaving(false);
    if (redirectIfUnauthenticated(res)) return;
    if (res.status !== RESULT.OK) {
      const stale = staleOf(res);
      if (stale) onStale(stale);
      else refused(res.body, res.message);
      return;
    }
    // The status line saying it is the confirmation; other tabs read it again.
    announceConnectionChanged({ kind: OPENBOWER_KIND });
    onSaved();
    onClose();
  }

  async function check() {
    setFormError("");
    setChecked(null);
    if (!ready()) return;
    setChecking(true);
    const res = await connectionActions.check({
      kind: OPENBOWER_KIND,
      settings: connectionSettingsOf(values),
      connection_id: connection?.id ?? null,
    });
    setChecking(false);
    if (redirectIfUnauthenticated(res)) return;
    if (res.status !== RESULT.OK) {
      const stale = staleOf(res);
      if (stale) onStale(stale);
      else refused(res.body, res.message);
      return;
    }
    setChecked(res.data);
    // A "no" about a setting is said under its box, as a refused save is.
    const field = checkedField(res.data);
    if (field) setServerErrors({ [field]: res.data.error ?? "" });
  }

  const busy = saving || checking;
  const serverError = errors[OPENBOWER_FIELD.SERVER];
  const keyError = errors[OPENBOWER_FIELD.KEY];
  const note = (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
      {connection && (
        <Button
          type="button"
          variant="outline"
          className="max-sm:w-full"
          onClick={() => void check()}
          loading={checking}
          disabled={saving}
        >
          {checking ? "Checking…" : "Check key"}
        </Button>
      )}
      {formError && (
        <p role="alert" className="text-danger">
          {formError}
        </p>
      )}
      {/* There from the start, so a screen reader reads the result out when it comes. */}
      <div role="status" className="text-muted">
        {checked && !formError && <CheckResult result={checked} />}
      </div>
    </div>
  );

  return (
    <Drawer
      open={open}
      onClose={busy ? () => {} : onClose}
      afterLeave={afterLeave}
      above={
        <MetaLine
          className="text-sm text-muted"
          items={[
            { key: "settings", content: SETTINGS_TITLE },
            { key: "area", content: OPENBOWER_AREA.name },
          ]}
        />
      }
      title={connection ? "Connection" : "Connect OpenBower"}
      footer={
        <FormActions note={note}>
          <Button type="button" variant="outline" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button type="submit" form={FORM_ID} loading={saving} disabled={checking}>
            {connection ? (saving ? "Saving…" : "Save changes") : saving ? "Connecting…" : "Connect"}
          </Button>
        </FormActions>
      }
    >
      <form id={FORM_ID} onSubmit={(event) => void save(event)} noValidate>
        {/* Off while saving: what's sent was read when it was pressed. */}
        <fieldset disabled={busy} className="min-w-0 space-y-6">
          {!connection && (
            <p className="rounded-sm border border-hairline bg-canvas px-3.5 py-3 text-sm text-muted">
              New to OpenBower? <OutboundLink href={ABOUT_OPENBOWER}>What it is</OutboundLink>
            </p>
          )}
          <FormField
            label="Server"
            htmlFor={id(OPENBOWER_FIELD.SERVER)}
            error={serverError}
            hint="The address this server uses to reach your OpenBower."
          >
            <UrlInput
              id={id(OPENBOWER_FIELD.SERVER)}
              value={values.serverUrl}
              // The drawer's Dialog focuses this as it opens (Headless UI).
              data-autofocus={!connection || undefined}
              invalid={Boolean(serverError)}
              // Its message: the error, else the hint (FormField gives both one id).
              aria-describedby={fieldMessageId(id(OPENBOWER_FIELD.SERVER))}
              onChange={(serverUrl) => change({ ...values, serverUrl })}
            />
          </FormField>
          <FormField
            label="API key"
            htmlFor={id(OPENBOWER_FIELD.KEY)}
            error={keyError}
            hint="Make one in your OpenBower under Settings | API keys."
          >
            <SavedOr
              id={id(OPENBOWER_FIELD.KEY)}
              label="API key"
              saved={connection ? MASKED : null}
              shown="Saved"
              value={values.apiKey}
              type="password"
              invalid={Boolean(keyError)}
              describedBy={fieldMessageId(id(OPENBOWER_FIELD.KEY))}
              onChange={(apiKey) => change({ ...values, apiKey })}
            />
          </FormField>
          {connection && (
            <div className="border-t border-hairline pt-4">
              <Button type="button" variant="outline" size="sm" className="text-danger" onClick={onDisconnect}>
                Disconnect
              </Button>
            </div>
          )}
        </fieldset>
      </form>
    </Drawer>
  );
}

/** What the check got back, one line: "Key works | 180 ms", or "Check
 * failed | 5,012 ms" (what's wrong said under the setting it names, else on
 * this line). */
function CheckResult({ result }: { result: ConnectionCheckResponse }) {
  return (
    <ResultLine
      ok={result.ok}
      okLabel="Key works"
      failLabel="Check failed"
      parts={result.error && !checkedField(result) ? [result.error] : []}
      durationMs={result.duration_ms}
    />
  );
}

/** The setting a failed check is about, when the form has a box for it. */
function checkedField(result: ConnectionCheckResponse): string | null {
  const shown: readonly string[] = Object.values(OPENBOWER_FIELD);
  return !result.ok && result.field && shown.includes(result.field) ? result.field : null;
}
