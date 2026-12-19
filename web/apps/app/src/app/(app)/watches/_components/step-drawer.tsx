"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { RESULT, fieldErrors, watchActions } from "@magpie/api-utils";
import { WatchActionKindSchema, type WatchActionKind, type WebhookTestResponse } from "@magpie/schema";
import { Button, Drawer, FormActions, MetaLine } from "@magpie/ui";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { withoutEdited } from "@/app/_lib/form-check";
import { REQUIRED } from "@/app/_lib/form-copy";
import { TestResult } from "../../_components/webhook-target/test-result";
import { STEP_KINDS, editRefusal, stepFieldErrors } from "../_lib/step-forms";
import type { StepWire } from "../_lib/steps";
import { STEP_EDITORS, type FormState } from "./step-forms";

const FORM_ID = "step-form";

/** Which step the drawer is for: a new one of `kind` at `rank` (none: the
 * end), or the saved `step`. `number` is its place in the chain. */
export type StepTarget =
  | { kind: WatchActionKind; number: number; rank?: number; step?: undefined }
  | { kind: WatchActionKind; number: number; step: StepWire; rank?: undefined };

/** One step's settings, for adding and editing alike (DESIGN.md, "Editing a
 * watch's steps"): its kind's form from the form registry, empty for a new
 * step, filled from a saved one, which keeps its id (and so its runs and
 * counts). Saving re-reads the page. Mount it only while it's wanted, and
 * unmount on `afterLeave`, so each opening starts fresh. */
export function StepDrawer({
  watchId,
  watchName,
  target,
  open,
  onClose,
  afterLeave,
}: {
  watchId: string;
  watchName: string;
  target: StepTarget;
  open: boolean;
  onClose: () => void;
  afterLeave: () => void;
}) {
  const router = useRouter();
  const editor = STEP_EDITORS[target.kind];
  const prior = target.step?.config ?? undefined;
  const [form, setForm] = useState<FormState | null>(() => editor?.start(prior) ?? null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState("");
  const [saving, setSaving] = useState(false);
  // Send a test (a webhook step's): what came back, and while it's out.
  const [tested, setTested] = useState<WebhookTestResponse | null>(null);
  const [testing, setTesting] = useState(false);
  const testable = target.kind === WatchActionKindSchema.enum.webhook;
  // Pressed Save with something still to fill in: the empty fields say so.
  const [tried, setTried] = useState(false);
  const { noun, one } = STEP_KINDS[target.kind];
  const editing = target.step !== undefined;
  // Settings that didn't come, or one the form can't show (a value newer
  // than this app): the step isn't edited here, since a guess would change
  // or drop them on save.
  // Bumped by a Save with something still to fill in: the first box that
  // needs something, empty or wrong, takes the focus, in the form's order (a
  // list's rows can mix the two).
  // The ids are read at the Save, not as people type afterwards.
  const [focusFlagged, setFocusFlagged] = useState(0);
  const flaggedIds = useRef<Set<string>>(new Set());
  useEffect(() => {
    if (!focusFlagged) return;
    const boxes = document.getElementById(FORM_ID)?.querySelectorAll<HTMLElement>("[id]") ?? [];
    [...boxes].find((box) => flaggedIds.current.has(box.id))?.focus();
  }, [focusFlagged]);
  const refusal = editRefusal(editing, prior, (saved) => editor?.unreadable(saved) ?? []);

  /** The step as it would save, or null after flagging what's still to fill in. */
  function ready() {
    if (form?.body) return form.body;
    setTried(true);
    flaggedIds.current = new Set(
      [...(form?.check.required ?? []), ...Object.keys(form?.check.problems ?? {})].map((field) => `${FORM_ID}-${field}`),
    );
    // Focused once the form has drawn with its "Required" messages, which
    // can open a closed Advanced to show one: before then the box isn't
    // there to take the focus.
    setFocusFlagged((count) => count + 1);
    return null;
  }

  /** A refusal's messages: under their fields, the rest above the buttons. */
  function refused(body: unknown, message: string) {
    const found = stepFieldErrors(fieldErrors(body), editor?.fields ?? [], editor?.maps ?? []);
    setErrors(found.fields);
    setFormError(found.other ?? (Object.keys(found.fields).length ? "" : message));
  }

  async function save(event: FormEvent) {
    event.preventDefault();
    const body = ready();
    if (!body) return;
    setSaving(true);
    const res = target.step
      ? await watchActions.editStep(target.step.id, body)
      : await watchActions.addStep(watchId, body, target.rank);
    setSaving(false);
    if (redirectIfUnauthenticated(res)) return;
    if (res.status !== RESULT.OK) {
      refused(res.body, res.message);
      return;
    }
    // The step appearing or changing in the list is the confirmation.
    onClose();
    router.refresh();
  }

  /** Send what the step would send, as typed (a saved one's masked
   * secrets kept by its id), and say what came back. */
  async function sendTest() {
    setFormError("");
    setTested(null);
    const body = ready();
    if (!body) return;
    // Only a webhook step has Send a test (`testable`); any other is a bug here.
    if (body.kind !== WatchActionKindSchema.enum.webhook) throw new Error(`a ${body.kind} step has no test`);
    setTesting(true);
    const res = await watchActions.testStep(watchId, { kind: body.kind, config: body.config, id: target.step?.id });
    setTesting(false);
    if (redirectIfUnauthenticated(res)) return;
    if (res.status !== RESULT.OK) {
      refused(res.body, res.message);
      return;
    }
    setTested(res.data);
  }

  const busy = saving || testing;
  // The footer says only what no field can: a refusal of the whole step, and
  // a test's result.
  const refusalNote = formError ? (
    <p role="alert" className="text-danger">
      {formError}
    </p>
  ) : null;
  const note =
    testable && !refusal ? (
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <Button
        type="button"
        variant="outline"
        // Full width on a phone, stacked with the form's buttons.
        className="max-sm:w-full"
        onClick={() => void sendTest()} loading={testing} disabled={saving}>
          {testing ? "Sending…" : "Send a test"}
        </Button>
        {refusalNote}
        {/* There from the start, so a screen reader reads the result out when it comes. */}
        <div role="status" className="text-muted">
          {tested && !formError && <TestResult result={tested} />}
        </div>
      </div>
    ) : (
      refusalNote
    );
  const required = tried
    ? Object.fromEntries((form?.check.required ?? []).map((field) => [field, form?.check.said?.[field] ?? REQUIRED]))
    : {};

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
            { key: "watch", content: watchName },
            { key: "step", content: `Step ${target.number}` },
          ]}
        />
      }
      title={editing ? `Edit ${noun}` : `Add ${one}`}
      footer={
        <FormActions note={note}>
          <Button type="button" variant="outline" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          {!refusal && (
            <Button type="submit" form={FORM_ID} loading={saving} disabled={testing}>
              {editing ? (saving ? "Saving…" : "Save step") : saving ? "Adding…" : "Add step"}
            </Button>
          )}
        </FormActions>
      }
    >
      <form id={FORM_ID} onSubmit={(event) => void save(event)} noValidate>
        {/* Off while saving: what's sent was read when it was pressed. */}
        <fieldset disabled={busy} className="min-w-0">
          {refusal ? (
            <p className="text-sm text-muted">{refusal}</p>
          ) : editor && (
            <editor.Fields
              watchId={watchId}
              place={target.step ? { stepId: target.step.id, rank: target.number - 1 } : { insertAt: target.number - 1 }}
              prior={prior}
              errors={{ ...required, ...errors }}
              idPrefix={FORM_ID}
              autoFocus={!editing}
              onState={setForm}
              onEdited={(fields) => {
                setErrors((current) => withoutEdited(current, fields));
                // A test's result and a refusal are for what was sent, as
                // Settings' drawer clears them.
                setTested(null);
                setFormError("");
              }}
            />
          )}
        </fieldset>
      </form>
    </Drawer>
  );
}
