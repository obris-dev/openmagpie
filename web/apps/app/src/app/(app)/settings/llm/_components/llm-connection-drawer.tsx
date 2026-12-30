"use client";

import { useState, type FormEvent } from "react";
import { RESULT, connectionActions, fieldErrors, isGone } from "@magpie/api-utils";
import { ReasoningEffortSchema, type ConnectionWire } from "@magpie/schema";
import {
  AdvancedSettings,
  Button,
  Checkbox,
  Drawer,
  FieldCallout,
  FormActions,
  FormField,
  Input,
  Label,
  MetaLine,
  Select,
  UrlInput,
  fieldMessageId,
  splitUrl,
  useNotification,
} from "@magpie/ui";

import { SavedOr } from "@/app/(app)/_components/saved-or";
import { CONNECTION_NAME_MAX } from "@/app/_lib/connection-form";
import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { withoutEdited } from "@/app/_lib/form-check";
import { REQUIRED } from "@/app/_lib/form-copy";
import { announceLlmConnectionSaved } from "@/app/_lib/llm-connection-channel";
import { MASKED } from "@/app/_lib/masked";
import { LLM_CONNECTION_RESOURCE } from "@/app/_lib/resource-kinds";
import { CHECK_WORDS, checkNotice, checkedFieldOf } from "@/app/_lib/test-notice";
import { TOUCH_TARGET } from "@/app/_lib/touch";
import { UsedByTabs, useUsedByTabs } from "../../_components/used-by";
import { LLM_AREA, SETTINGS_TITLE, areaTitle } from "../../_lib/settings-areas";
import {
  LLM_FIELD,
  LLM_KIND,
  REASONING_LABEL,
  REASONING_UNSET,
  checkLlmForm,
  editedLlmFields,
  emptyLlmForm,
  foundAddressParts,
  hasSavedKey,
  llmAddressHint,
  llmFormOf,
  llmSettingsOf,
  llmShownFields,
  llmWriteOf,
  splitLlmRefusal,
  type LlmFormValues,
} from "../_lib/llm-connection-form";

const FORM_ID = "llm-connection";
// Which button was pressed with a required box empty.
const TRIED = { CHECK: "check", SAVE: "save" } as const;
type Tried = (typeof TRIED)[keyof typeof TRIED];
const id = (field: string) => `${FORM_ID}-${field}`;

const ADDRESS_HINT = "The address of an OpenAI-compatible API, as this server reaches it. It usually ends in /v1.";

/** Reasoning's choices: unset (not sent), then each level the API takes. */
const REASONING_OPTIONS: { value: LlmFormValues["reasoning"]; label: string }[] = [
  { value: REASONING_UNSET, label: "Model's default" },
  ...ReasoningEffortSchema.options.map((effort) => ({ value: effort, label: REASONING_LABEL[effort] })),
];

/** What the last check listed, and the address and key it was for: its
 * models are offered only while the boxes still say the same. */
type LastCheck = { of: { address: string; apiKey: string }; models: string[] };

/** An LLM connection's form (DESIGN.md, Settings): its name, address, key,
 * default model and whether it's the default, with Reasoning under
 * Advanced, and "Check connection" beside the buttons, which asks the LLM
 * without saving and lists what it serves for Default model. A new one shows
 * its name, address and key until a check reaches it. Without `connection`
 * it creates one (`first`: the account has none, so it's the default
 * whatever's ticked); an edit opens on what its last check listed
 * (`reportedModels`). An edit's Used by is a tab. Mount it only while it's
 * wanted, so each opening starts fresh. */
export function LlmConnectionDrawer({
  open,
  onClose,
  afterLeave,
  connection,
  reportedModels = [],
  first,
  onSaved,
  onGone,
}: {
  open: boolean;
  onClose: () => void;
  afterLeave: () => void;
  connection?: ConnectionWire;
  reportedModels?: string[];
  first: boolean;
  onSaved: () => void;
  /** The connection was deleted elsewhere (a save or its Used by found it
   * gone): the list closes this and says so. */
  onGone: () => void;
}) {
  const tabs = useUsedByTabs(LLM_CONNECTION_RESOURCE, connection?.id ?? null, open, onGone);
  const [values, setValues] = useState<LlmFormValues>(() =>
    connection ? llmFormOf(connection) : emptyLlmForm({ first }),
  );
  const [lastCheck, setLastCheck] = useState<LastCheck | null>(() =>
    connection ? { of: { address: values.address, apiKey: values.apiKey }, models: reportedModels } : null,
  );
  const [serverErrors, setServerErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState("");
  // What was last pressed with a required box empty: a check needs fewer.
  const [tried, setTried] = useState<Tried | null>(null);
  const [saving, setSaving] = useState(false);
  const [checking, setChecking] = useState(false);
  // A new connection shows the rest once a check reached it, and keeps it
  // shown (an edit was reached when it was saved).
  const [reached, setReached] = useState(Boolean(connection));
  // Read when the box is left or its scheme changes (kept while it's typed
  // in, so it doesn't change under the cursor); a saved address as it opens.
  const [addressHint, setAddressHint] = useState(() => (connection ? llmAddressHint(values.address) : null));
  // Where a failed check found it answers, offered while the box holds the
  // address it checked.
  const [found, setFound] = useState<{ of: string; at: string } | null>(null);
  const notify = useNotification();

  const editing = Boolean(connection);
  const shown = llmShownFields(reached);
  const formCheck = checkLlmForm(values, { forCheck: tried === TRIED.CHECK, editing });
  const errors: Record<string, string> = {
    ...(tried ? Object.fromEntries(formCheck.required.map((field) => [field, REQUIRED])) : {}),
    ...serverErrors,
  };

  function change(next: LlmFormValues) {
    const edited = editedLlmFields(values, next);
    setValues(next);
    setServerErrors((current) => withoutEdited(current, edited));
    setFormError("");
  }

  function changeAddress(address: string) {
    change({ ...values, address });
    // A scheme picked from the box's own menu: there's no typing to wait for.
    if (splitUrl(address).scheme !== splitUrl(values.address).scheme) setAddressHint(llmAddressHint(address));
  }

  function takeFound(address: string) {
    applyFix(address);
    // The address was found answering: checking it is the next step.
    void check({ ...values, address });
  }

  function applyFix(address: string) {
    change({ ...values, address });
    setAddressHint(llmAddressHint(address));
    // The button leaves with its hint: the focus goes back to the box.
    document.getElementById(id(LLM_FIELD.ADDRESS))?.focus();
  }

  function refused(body: unknown, message: string) {
    const split = splitLlmRefusal(fieldErrors(body), message, shown);
    setServerErrors(split.fields);
    setFormError(split.footer);
  }

  function ready(pressed: Tried, current: LlmFormValues = values): boolean {
    const missing = checkLlmForm(current, { forCheck: pressed === TRIED.CHECK, editing }).required[0];
    if (!missing) return true;
    setTried(pressed);
    document.getElementById(id(missing))?.focus();
    return false;
  }

  async function save(event: FormEvent) {
    event.preventDefault();
    setFormError("");
    if (!ready(TRIED.SAVE)) return;
    setSaving(true);
    const write = llmWriteOf(values);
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
    // The list showing it is the confirmation; the list in another tab hears it.
    if (res.data.id) announceLlmConnectionSaved({ id: res.data.id, created: !connection });
    onSaved();
    onClose();
  }

  function checkFirst(event: FormEvent) {
    event.preventDefault();
    void check();
  }

  async function check(current: LlmFormValues = values) {
    setFormError("");
    setFound(null);
    if (!ready(TRIED.CHECK, current)) return;
    setChecking(true);
    const checked = { address: current.address, apiKey: current.apiKey };
    const res = await connectionActions.check({
      kind: LLM_KIND,
      settings: llmSettingsOf(current),
      connection_id: connection?.id ?? null,
    });
    setChecking(false);
    if (redirectIfUnauthenticated(res)) return;
    if (connection && isGone(res)) return onGone();
    if (res.status !== RESULT.OK) {
      refused(res.body, res.message);
      return;
    }
    // What it listed for these settings, none when it answered without a list.
    setLastCheck({ of: checked, models: res.data.models ?? [] });
    if (res.data.answers_at) setFound({ of: current.address, at: res.data.answers_at });
    if (res.data.ok) setReached(true);
    // A "no" about a setting on screen is said under its box, as a refused save is.
    const field = checkedFieldOf(res.data, llmShownFields(reached || res.data.ok));
    if (field) setServerErrors({ [field]: res.data.error ?? "" });
    else if (res.data.ok) setServerErrors({});
    notify(checkNotice(res.data, { saidUnderField: field !== null, worked: CHECK_WORDS.CONNECTION_WORKS }));
  }

  const busy = saving || checking;
  const checkedNow =
    lastCheck !== null && lastCheck.of.address === values.address && lastCheck.of.apiKey === values.apiKey;
  const models = checkedNow ? lastCheck.models : [];
  // Default model: a pick of what the LLM served for these settings (a saved
  // model it didn't list stays as itself); typed otherwise.
  const modelOptions = models.length
    ? [...(values.model && !models.includes(values.model) ? [values.model] : []), ...models].map((model) => ({
        value: model,
        label: model,
      }))
    : null;
  const modelHint = modelOptions
    ? undefined
    : checkedNow
      ? "It listed no models. Enter the one steps use."
      : "Check connection lists the models it serves.";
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
  const fix = addressHint?.fix ?? null;
  const offered = found !== null && found.of === values.address ? found.at : null;

  const form = (
    <form id={FORM_ID} onSubmit={(event) => void (reached ? save(event) : checkFirst(event))} noValidate>
      {/* Off while saving: what's sent was read when it was pressed. */}
      <fieldset disabled={busy} className="min-w-0 space-y-6">
        <FormField
          label="Name"
          htmlFor={id(LLM_FIELD.NAME)}
          optional={!connection}
          error={errors[LLM_FIELD.NAME]}
          hint={connection ? undefined : "Left empty, it's named for its address."}
        >
          <Input
            id={id(LLM_FIELD.NAME)}
            value={values.name}
            maxLength={CONNECTION_NAME_MAX}
            data-autofocus={!connection || undefined}
            invalid={Boolean(errors[LLM_FIELD.NAME])}
            aria-describedby={fieldMessageId(id(LLM_FIELD.NAME))}
            onChange={(event) => change({ ...values, name: event.target.value })}
          />
        </FormField>
        <FormField
          label="Address"
          htmlFor={id(LLM_FIELD.ADDRESS)}
          error={errors[LLM_FIELD.ADDRESS]}
          // What it says about the address stays under a failed check's
          // error: that's when its fix is wanted, unless a check found it.
          keepHint={addressHint !== null && !offered}
          callout={
            offered && (
              <FieldCallout
                action={
                  <Button type="button" variant="outline" size="sm" onClick={() => takeFound(offered)}>
                    Use this address
                  </Button>
                }
              >
                Found one at <FoundAddress typed={values.address} found={offered} />.
              </FieldCallout>
            )
          }
          hint={
            addressHint ? (
              <>
                {fix && (
                  <>
                    <button
                      type="button"
                      onClick={() => applyFix(fix.address)}
                      className={`${TOUCH_TARGET} font-medium text-accent hover:underline`}
                    >
                      {fix.label}
                    </button>{" "}
                  </>
                )}
                {addressHint.notes.join(" ")}
              </>
            ) : (
              ADDRESS_HINT
            )
          }
        >
          <UrlInput
            id={id(LLM_FIELD.ADDRESS)}
            value={values.address}
            onBlur={() => setAddressHint(llmAddressHint(values.address))}
            invalid={Boolean(errors[LLM_FIELD.ADDRESS])}
            aria-describedby={fieldMessageId(id(LLM_FIELD.ADDRESS))}
            onChange={changeAddress}
          />
        </FormField>
        <FormField
          label="API key"
          htmlFor={id(LLM_FIELD.KEY)}
          optional
          error={errors[LLM_FIELD.KEY]}
          hint="Hosted providers need one. Local servers like Ollama usually don't."
        >
          <SavedOr
            id={id(LLM_FIELD.KEY)}
            label="API key"
            saved={hasSavedKey(connection ?? null) ? MASKED : null}
            shown="Saved"
            value={values.apiKey}
            type="password"
            invalid={Boolean(errors[LLM_FIELD.KEY])}
            describedBy={fieldMessageId(id(LLM_FIELD.KEY))}
            onChange={(apiKey) => change({ ...values, apiKey })}
          />
        </FormField>
        {reached && (
          <>
            <FormField
              label="Default model"
              htmlFor={id(LLM_FIELD.MODEL)}
              error={errors[LLM_FIELD.MODEL]}
              hint={modelHint}
            >
              {modelOptions ? (
                <Select
                  id={id(LLM_FIELD.MODEL)}
                  label="Default model"
                  value={values.model || null}
                  onChange={(model) => change({ ...values, model })}
                  options={modelOptions}
                  invalid={Boolean(errors[LLM_FIELD.MODEL])}
                  describedBy={fieldMessageId(id(LLM_FIELD.MODEL))}
                />
              ) : (
                <Input
                  id={id(LLM_FIELD.MODEL)}
                  value={values.model}
                  invalid={Boolean(errors[LLM_FIELD.MODEL])}
                  aria-describedby={fieldMessageId(id(LLM_FIELD.MODEL))}
                  onChange={(event) => change({ ...values, model: event.target.value })}
                />
              )}
            </FormField>
            {/* The default stays one until another is made the default; the
                account's first is the default whatever's ticked. */}
            {!connection?.is_default && !first && (
              <div className="flex gap-3">
                <Checkbox
                  id={id(LLM_FIELD.DEFAULT)}
                  checked={values.isDefault}
                  aria-describedby={`${id(LLM_FIELD.DEFAULT)}-hint`}
                  className="relative top-0.5"
                  onChange={(event) => change({ ...values, isDefault: event.target.checked })}
                />
                <div>
                  <Label htmlFor={id(LLM_FIELD.DEFAULT)}>Use as the default connection</Label>
                  <p id={`${id(LLM_FIELD.DEFAULT)}-hint`} className="text-xs text-muted">
                    Steps set to Default use its default model.
                  </p>
                </div>
              </div>
            )}
            <AdvancedSettings
              changed={values.reasoning === REASONING_UNSET ? [] : [`Reasoning ${REASONING_LABEL[values.reasoning]}`]}
              open={Boolean(errors[LLM_FIELD.REASONING])}
            >
              <FormField label="Reasoning" htmlFor={id(LLM_FIELD.REASONING)} error={errors[LLM_FIELD.REASONING]}>
                <Select
                  id={id(LLM_FIELD.REASONING)}
                  label="Reasoning"
                  value={values.reasoning}
                  onChange={(reasoning) => change({ ...values, reasoning })}
                  options={REASONING_OPTIONS}
                  invalid={Boolean(errors[LLM_FIELD.REASONING])}
                  describedBy={fieldMessageId(id(LLM_FIELD.REASONING))}
                />
              </FormField>
            </AdvancedSettings>
          </>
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
            { key: "area", content: areaTitle(LLM_AREA) },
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
        kind={LLM_CONNECTION_RESOURCE}
        id={connection?.id ?? null}
        label={connection?.name ?? ""}
        form={form}
        busy={busy}
        tabs={tabs}
      />
    </Drawer>
  );
}

/** The address a check found, the parts that differ from what was typed tinted. */
function FoundAddress({ typed, found }: { typed: string; found: string }) {
  return (
    <span className="font-mono break-all text-foreground">
      {foundAddressParts(typed, found).map((part, at) =>
        part.changed ? (
          <mark key={at} className="rounded-[3px] bg-signal-soft px-px text-foreground">
            {part.text}
          </mark>
        ) : (
          <span key={at}>{part.text}</span>
        ),
      )}
    </span>
  );
}
