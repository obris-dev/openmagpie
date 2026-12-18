"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { RESULT, fieldErrors, webhookActions } from "@magpie/api-utils";
import type { WebhookTestResponse, WebhookUsedByResponse, WebhookWire } from "@magpie/schema";
import {
  AdvancedSettings,
  Button,
  Drawer,
  EmptyState,
  FormActions,
  FormField,
  Input,
  MetaLine,
  PanelTabs,
  Skeleton,
  fieldMessageId,
} from "@magpie/ui";

import { TargetAdvancedFields, TargetFields } from "@/app/(app)/_components/webhook-target/target-fields";
import { announceWebhookSaved } from "@/app/_lib/webhook-channel";
import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { withoutEdited, type FormCheck } from "@/app/_lib/form-check";
import { REQUIRED } from "@/app/_lib/form-copy";
import { targetAdvancedError, targetChanged } from "@/app/_lib/webhook-target";
import {
  NAME_FIELD,
  NAME_MAX,
  checkWebhookForm,
  checkWebhookTarget,
  editedFields,
  emptyWebhookForm,
  splitRefusal,
  webhookFormOf,
  webhookTestOf,
  webhookWriteOf,
  type WebhookFormValues,
} from "../_lib/webhook-form";
import { TestResult } from "../../../_components/webhook-target/test-result";
import { SLOW_READ_MS } from "@/app/_lib/slow-read";
import { SETTINGS_TITLE, WEBHOOKS_AREA } from "../../_lib/settings-areas";
import { UsedByList, useUsedBy } from "./used-by";

const FORM_ID = "webhook-form";

/** An edited webhook's tabs: its settings, and the watches that use it. */
const TAB = { SETTINGS: "settings", USED_BY: "used-by" } as const;
type DrawerTab = (typeof TAB)[keyof typeof TAB];

/** What the Used by tab says when it couldn't read them, beside Retry. */
const USED_BY_UNREAD = "Couldn't load the watches that use this webhook.";
const NAME_ID = `${FORM_ID}-${NAME_FIELD}`;

/** A saved webhook's form (DESIGN.md, Settings): its name, then where it
 * sends and how it signs in, with the same fields a step's own URL has, and
 * "Send a test" beside the buttons. Without `webhook` it creates one. Mount
 * it only while it's wanted, and unmount on `afterLeave`, so each opening
 * starts fresh. */
export function WebhookDrawer({
  open,
  onClose,
  afterLeave,
  webhook,
  onSaved,
}: {
  open: boolean;
  onClose: () => void;
  afterLeave: () => void;
  webhook?: WebhookWire;
  onSaved: () => void;
}) {
  // The watches that use it (an edit's Used by tab).
  const { read: used, retry: reread } = useUsedBy(webhook?.id ?? null, open);
  const [tab, setTab] = useState<DrawerTab>(TAB.SETTINGS);
  const [values, setValues] = useState<WebhookFormValues>(() => (webhook ? webhookFormOf(webhook) : emptyWebhookForm()));
  // The server's refusals, by field; each clears as the field it's about changes.
  const [serverErrors, setServerErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState("");
  // What was last pressed and held back (Save needs a name; a test doesn't).
  const [tried, setTried] = useState<"save" | "test" | null>(null);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [tested, setTested] = useState<WebhookTestResponse | null>(null);

  const check = checkWebhookForm(values);
  const shownRequired = tried === "save" ? check.required : tried === "test" ? checkWebhookTarget(values).required : [];
  const required = Object.fromEntries(shownRequired.map((field) => [field, REQUIRED]));
  const errors: Record<string, string> = { ...required, ...(check.problems as Record<string, string>), ...serverErrors };

  // After a refused Save or test, the first flagged box takes the focus once
  // the form has drawn its messages (which can open a closed Advanced).
  const [focusFlagged, setFocusFlagged] = useState(0);
  const flagged = useRef<Set<string>>(new Set());
  useEffect(() => {
    if (!focusFlagged) return;
    const boxes = document.getElementById(FORM_ID)?.querySelectorAll<HTMLElement>("[id]") ?? [];
    [...boxes].find((box) => flagged.current.has(box.id))?.focus();
  }, [focusFlagged]);

  function change(next: WebhookFormValues) {
    const edited = editedFields(values, next);
    setValues(next);
    setServerErrors((current) => withoutEdited(current, edited));
    setFormError("");
    setTested(null);
  }

  /** Whether `pressed` can go out, by its `check` (Save's, or the target's
   * alone for a test); if not, its messages show and the first flagged box
   * takes the focus. */
  function ready(pressed: "save" | "test", check: FormCheck): boolean {
    if (!check.required.length && !Object.keys(check.problems).length) return true;
    setTried(pressed);
    flagged.current = new Set([...check.required, ...Object.keys(check.problems)].map((field) => `${FORM_ID}-${field}`));
    setFocusFlagged((count) => count + 1);
    return false;
  }

  function refused(body: unknown, message: string) {
    const split = splitRefusal(fieldErrors(body), message);
    setServerErrors(split.fields);
    setFormError(split.footer);
  }

  async function save(event: FormEvent) {
    event.preventDefault();
    setFormError("");
    if (!ready("save", check)) return;
    setSaving(true);
    const write = webhookWriteOf(values);
    const res = webhook ? await webhookActions.update(webhook.id, write) : await webhookActions.create(write);
    setSaving(false);
    if (redirectIfUnauthenticated(res)) return;
    if (res.status !== RESULT.OK) {
      refused(res.body, res.message);
      return;
    }
    // The list showing it (and a step's Send to in another tab picking it)
    // is the confirmation.
    if (res.data.id) announceWebhookSaved({ id: res.data.id, created: !webhook });
    onSaved();
    onClose();
  }

  async function sendTest() {
    setFormError("");
    setTested(null);
    if (!ready("test", checkWebhookTarget(values))) return;
    setTesting(true);
    const res = await webhookActions.test(webhookTestOf(values, webhook?.id ?? null));
    setTesting(false);
    if (redirectIfUnauthenticated(res)) return;
    if (res.status !== RESULT.OK) {
      refused(res.body, res.message);
      return;
    }
    setTested(res.data);
  }

  const busy = saving || testing;
  const note = (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
      <Button
        type="button"
        variant="outline"
        // Full width on a phone, stacked with the form's buttons.
        className="max-sm:w-full"
        onClick={() => void sendTest()} loading={testing} disabled={saving}>
        {testing ? "Sending…" : "Send a test"}
      </Button>
      {formError && (
        <p role="alert" className="text-danger">
          {formError}
        </p>
      )}
      {/* There from the start, so a screen reader reads the result out when it comes. */}
      <div role="status" className="text-muted">
        {tested && !formError && <TestResult result={tested} />}
      </div>
    </div>
  );

  const form = (
        <form id={FORM_ID} onSubmit={(event) => void save(event)} noValidate>
          {/* Off while saving: what's sent was read when it was pressed. */}
          <fieldset disabled={busy} className="min-w-0 space-y-6">
            <FormField label="Name" htmlFor={NAME_ID} error={errors[NAME_FIELD]}>
              <Input
                id={NAME_ID}
                value={values.name}
                maxLength={NAME_MAX}
                // The drawer's Dialog focuses this as it opens (Headless UI).
                data-autofocus={!webhook || undefined}
                invalid={Boolean(errors[NAME_FIELD])}
                aria-describedby={errors[NAME_FIELD] ? fieldMessageId(NAME_ID) : undefined}
                onChange={(event) => change({ ...values, name: event.target.value })}
              />
            </FormField>
            <TargetFields
              values={values}
              onChange={(target) => change({ ...values, ...target })}
              errors={errors}
              idPrefix={FORM_ID}
              autoFocus={false}
            />
            <AdvancedSettings changed={targetChanged(values)} open={targetAdvancedError(errors)}>
              <TargetAdvancedFields
                values={values}
                onChange={(target) => change({ ...values, ...target })}
                errors={errors}
                idPrefix={FORM_ID}
              />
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
            { key: "area", content: WEBHOOKS_AREA.name },
          ]}
        />
      }
      title={webhook ? webhook.name : "New webhook"}
      // Save and Send a test are the settings' own: Used by is read only.
      footer={
        webhook && tab !== TAB.SETTINGS ? undefined : (
        <FormActions note={note}>
          <Button type="button" variant="outline" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button type="submit" form={FORM_ID} loading={saving} disabled={testing}>
            {webhook ? (saving ? "Saving…" : "Save changes") : saving ? "Adding…" : "Add webhook"}
          </Button>
        </FormActions>
        )
      }
    >
      {webhook ? (
        <PanelTabs
          label={webhook.name}
          selected={tab}
          onChange={(key) => setTab(key as DrawerTab)}
          // Held while Save or Send a test is out: its answer shows on Settings.
          disabled={busy}
          tabs={[
            { key: TAB.SETTINGS, label: "Settings", panel: form },
            {
              key: TAB.USED_BY,
              label: "Used by",
              // Watches, as the tab's rows are (an older server sends no count: the rows it named).
              count: used ? (used.watch_count ?? 0) : undefined,
              panel: <UsedByPanel webhookId={webhook.id} used={used} onRetry={reread} />,
            },
          ]}
        />
      ) : (
        form
      )}
    </Drawer>
  );
}

/** The Used by tab: one row per watch with a step that sends to it. While
 * it's read, nothing, then a skeleton past `SLOW_READ_MS` (DESIGN, Loading);
 * what's wrong with Retry if it couldn't be. */
function UsedByPanel({
  webhookId,
  used,
  onRetry,
}: {
  webhookId: string;
  used: WebhookUsedByResponse | null | undefined;
  onRetry: () => void;
}) {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    if (used !== undefined) return;
    const timer = setTimeout(() => setSlow(true), SLOW_READ_MS);
    return () => clearTimeout(timer);
  }, [used]);
  if (used === undefined) {
    return slow ? (
      <div className="space-y-2" role="status">
        <span className="sr-only">Reading the watches that use this webhook…</span>
        <Skeleton className="h-4 w-2/3" />
        <Skeleton className="h-4 w-1/2" />
      </div>
    ) : null;
  }
  if (used === null) {
    return (
      <div className="flex items-center justify-between gap-3 text-sm">
        <p role="alert" className="text-danger">
          {USED_BY_UNREAD}
        </p>
        <Button type="button" variant="outline" size="sm" onClick={onRetry}>
          Retry
        </Button>
      </div>
    );
  }
  if (!used.watch_count) return <EmptyState title="No watch sends to this webhook" />;
  return <UsedByList webhookId={webhookId} used={used} />;
}
