"use client";

import { useState, type FormEvent } from "react";
import { RESULT, connectionActions, fieldErrors, isGone } from "@magpie/api-utils";
import type { ConnectionWire } from "@magpie/schema";
import {
  AdvancedSettings,
  Button,
  Drawer,
  FormActions,
  FormField,
  Input,
  MetaLine,
  UrlInput,
  fieldMessageId,
  useNotification,
} from "@magpie/ui";

import { SavedOr } from "@/app/(app)/_components/saved-or";
import { CONNECTION_NAME_MAX } from "@/app/_lib/connection-form";
import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { withoutEdited } from "@/app/_lib/form-check";
import { REQUIRED } from "@/app/_lib/form-copy";
import { MASKED } from "@/app/_lib/masked";
import { announceSlackConnectionSaved } from "@/app/_lib/slack-connection-channel";
import { CHECK_WORDS, checkNotice, checkedFieldOf } from "@/app/_lib/test-notice";
import { SLACK_CONNECTION_RESOURCE } from "@/app/_lib/resource-kinds";
import { UsedByTabs, useUsedByTabs } from "../../_components/used-by";
import { SETTINGS_TITLE, SLACK_AREA, areaTitle } from "../../_lib/settings-areas";
import {
  SLACK_FIELD,
  SLACK_KIND,
  SLACK_SHOWN_FIELDS,
  apiChange,
  checkSlackForm,
  editedSlackFields,
  emptySlackForm,
  hasSavedToken,
  slackFormOf,
  slackSettingsOf,
  slackWriteOf,
  splitSlackRefusal,
  type SlackFormValues,
} from "../_lib/slack-connection-form";
import { SlackAppSteps } from "./slack-app-steps";

const FORM_ID = "slack-connection";
const id = (field: string) => `${FORM_ID}-${field}`;

/** A Slack connection's form (DESIGN.md, Settings): a new one starts with how
 * its Slack app is made, then its name and bot token, with the API address
 * under Advanced; "Check connection" asks Slack without saving, and a new
 * one is created once a check reached it. An edit sends its API address
 * back as saved. Mount it only while it's wanted, so each opening starts
 * fresh. */
export function SlackConnectionDrawer({
  open,
  onClose,
  afterLeave,
  connection,
  onSaved,
  onGone,
}: {
  open: boolean;
  onClose: () => void;
  afterLeave: () => void;
  connection?: ConnectionWire;
  onSaved: () => void;
  /** The connection was deleted elsewhere: the list closes this and says so. */
  onGone: () => void;
}) {
  const tabs = useUsedByTabs(SLACK_CONNECTION_RESOURCE, connection?.id ?? null, open, onGone);
  const [values, setValues] = useState<SlackFormValues>(() =>
    connection ? slackFormOf(connection) : emptySlackForm(),
  );
  const [serverErrors, setServerErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState("");
  // Save or Check connection was pressed with a required box empty.
  const [tried, setTried] = useState(false);
  const [saving, setSaving] = useState(false);
  const [checking, setChecking] = useState(false);
  // A new connection is created once a check reached Slack (an edit was
  // reached when it was saved).
  const [reached, setReached] = useState(Boolean(connection));
  const notify = useNotification();

  const editing = Boolean(connection);
  const formCheck = checkSlackForm(values, { editing });
  const errors: Record<string, string> = {
    ...(tried ? Object.fromEntries(formCheck.required.map((field) => [field, REQUIRED])) : {}),
    ...serverErrors,
  };

  function change(next: SlackFormValues) {
    const edited = editedSlackFields(values, next);
    setValues(next);
    setServerErrors((current) => withoutEdited(current, edited));
    setFormError("");
  }

  function refused(body: unknown, message: string) {
    const split = splitSlackRefusal(fieldErrors(body), message);
    setServerErrors(split.fields);
    setFormError(split.footer);
  }

  function ready(): boolean {
    const missing = formCheck.required[0];
    if (!missing) return true;
    setTried(true);
    document.getElementById(id(missing))?.focus();
    return false;
  }

  async function save(event: FormEvent) {
    event.preventDefault();
    setFormError("");
    if (!ready()) return;
    setSaving(true);
    const write = slackWriteOf(values);
    const res = connection
      ? await connectionActions.update(connection.id, write)
      : await connectionActions.create(write);
    setSaving(false);
    if (redirectIfUnauthenticated(res)) return;
    if (connection && isGone(res)) return onGone();
    if (res.status !== RESULT.OK) {
      refused(res.body, res.message);
      return;
    }
    if (res.data.id) announceSlackConnectionSaved({ id: res.data.id, created: !connection });
    onSaved();
    onClose();
  }

  async function check(event?: FormEvent) {
    event?.preventDefault();
    setFormError("");
    if (!ready()) return;
    setChecking(true);
    const res = await connectionActions.check({
      kind: SLACK_KIND,
      settings: slackSettingsOf(values),
      connection_id: connection?.id ?? null,
    });
    setChecking(false);
    if (redirectIfUnauthenticated(res)) return;
    if (connection && isGone(res)) return onGone();
    if (res.status !== RESULT.OK) {
      refused(res.body, res.message);
      return;
    }
    if (res.data.ok) setReached(true);
    // A "no" about a setting on screen is said under its box, as a refused save is.
    const field = checkedFieldOf(res.data, SLACK_SHOWN_FIELDS);
    if (field) setServerErrors({ [field]: res.data.error ?? "" });
    else if (res.data.ok) setServerErrors({});
    notify(
      checkNotice(res.data, {
        saidUnderField: field !== null,
        worked: CHECK_WORDS.CONNECTION_WORKS,
        account: res.data.workspace,
      }),
    );
  }

  const busy = saving || checking;
  const note = formError ? (
    <p role="alert" className="text-danger">
      {formError}
    </p>
  ) : null;
  const secondary = reached && (
    <Button type="button" variant="outline" onClick={() => void check()} loading={checking} disabled={saving}>
      {checking ? "Checking…" : "Check connection"}
    </Button>
  );
  const primaryLabel = editing
    ? saving
      ? "Saving…"
      : "Save changes"
    : !reached
      ? checking
        ? "Checking…"
        : "Check connection"
      : saving
        ? "Creating…"
        : "Create connection";

  const form = (
    <form id={FORM_ID} onSubmit={(event) => void (reached ? save(event) : check(event))} noValidate>
      {/* Off while saving: what's sent was read when it was pressed. */}
      <fieldset disabled={busy} className="min-w-0 space-y-6">
        {!connection && <SlackAppSteps />}
        <FormField
          label="Name"
          htmlFor={id(SLACK_FIELD.NAME)}
          optional={!connection}
          error={errors[SLACK_FIELD.NAME]}
          hint={connection ? undefined : "Left empty, it's named for its workspace."}
        >
          <Input
            id={id(SLACK_FIELD.NAME)}
            value={values.name}
            maxLength={CONNECTION_NAME_MAX}
            // The drawer's Dialog focuses this as it opens (Headless UI).
            data-autofocus={!connection || undefined}
            invalid={Boolean(errors[SLACK_FIELD.NAME])}
            aria-describedby={fieldMessageId(id(SLACK_FIELD.NAME))}
            onChange={(event) => change({ ...values, name: event.target.value })}
          />
        </FormField>
        <FormField
          label="Bot token"
          htmlFor={id(SLACK_FIELD.TOKEN)}
          error={errors[SLACK_FIELD.TOKEN]}
          hint="Copy it from the app's OAuth & Permissions page in Slack."
        >
          <SavedOr
            id={id(SLACK_FIELD.TOKEN)}
            label="Bot token"
            saved={hasSavedToken(connection ?? null) ? MASKED : null}
            shown="Saved"
            value={values.token}
            type="password"
            placeholder="xoxb-…"
            invalid={Boolean(errors[SLACK_FIELD.TOKEN])}
            describedBy={fieldMessageId(id(SLACK_FIELD.TOKEN))}
            onChange={(token) => change({ ...values, token })}
          />
        </FormField>
        <AdvancedSettings changed={apiChange(values)} open={Boolean(errors[SLACK_FIELD.API])}>
          <FormField
            label="API address"
            htmlFor={id(SLACK_FIELD.API)}
            error={errors[SLACK_FIELD.API]}
            hint="Change it only for GovSlack, whose address is https://slack-gov.com/api."
          >
            <UrlInput
              id={id(SLACK_FIELD.API)}
              value={values.apiUrl}
              invalid={Boolean(errors[SLACK_FIELD.API])}
              aria-describedby={fieldMessageId(id(SLACK_FIELD.API))}
              onChange={(apiUrl) => change({ ...values, apiUrl })}
            />
          </FormField>
        </AdvancedSettings>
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
            { key: "area", content: areaTitle(SLACK_AREA) },
          ]}
        />
      }
      title={connection ? connection.name : "New connection"}
      footer={
        !tabs.onSettings ? undefined : (
          <FormActions note={note} secondary={secondary}>
            <Button type="button" variant="outline" onClick={onClose} disabled={busy}>
              Cancel
            </Button>
            <Button type="submit" form={FORM_ID} loading={saving || (!reached && checking)} disabled={reached && checking}>
              {primaryLabel}
            </Button>
          </FormActions>
        )
      }
    >
      <UsedByTabs
        kind={SLACK_CONNECTION_RESOURCE}
        id={connection?.id ?? null}
        label={connection?.name ?? ""}
        form={form}
        busy={busy}
        tabs={tabs}
      />
    </Drawer>
  );
}
