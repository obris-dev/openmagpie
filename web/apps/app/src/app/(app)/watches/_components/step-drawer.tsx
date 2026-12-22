"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { RESULT, fieldErrors, isGone, watchActions } from "@magpie/api-utils";
import type { WatchActionKind } from "@magpie/schema";
import { Button, Drawer, FormActions, MetaLine, Tooltip, useNotification } from "@magpie/ui";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { withoutEdited } from "@/app/_lib/form-check";
import { REQUIRED, deletedTitle } from "@/app/_lib/form-copy";
import { testNotice } from "@/app/_lib/test-notice";
import { STEP_KINDS, STEP_ROLE, editRefusal, stepFieldErrors, stepSaveOf } from "../_lib/step-forms";
import { stepTitle, type StepWire } from "../_lib/steps";
import { STEP_EDITORS, type FormState, type SaveOutcome } from "./step-forms";

/** A test's field for the saved step it sends as. */
const TESTED_STEP = "id";
const FORM_ID = "step-form";

/** Which step the drawer is for: a new one of `kind` at `rank` (none: the
 * end), or the saved `step`. `number` is its place in the chain. */
export type StepTarget =
  | { kind: WatchActionKind; number: number; rank?: number; step?: undefined }
  | { kind: WatchActionKind; number: number; step: StepWire; rank?: undefined };

/** One step's settings, for adding and editing alike (DESIGN.md, "Editing a
 * watch's steps"): its kind's form from the form registry, empty for a new
 * step, filled from a saved one, which keeps its id (and so its runs and
 * counts). Saving re-reads the page. A step (or watch) deleted elsewhere
 * closes it, saying so, as Settings' drawers do. Mount it only while it's
 * wanted, and unmount on `afterLeave`, so each opening starts fresh. */
export function StepDrawer({
  watchId,
  watchName,
  target,
  open,
  onClose,
  afterLeave,
  onGone,
}: {
  watchId: string;
  watchName: string;
  target: StepTarget;
  open: boolean;
  onClose: () => void;
  afterLeave: () => void;
  /** Where the page goes once the step is found deleted elsewhere (the
   * drawer has closed and said so); without it, the page reads again. */
  onGone?: () => void;
}) {
  const router = useRouter();
  const editor = STEP_EDITORS[target.kind];
  const prior = target.step?.config ?? undefined;
  const [form, setForm] = useState<FormState | null>(() => editor?.start(prior) ?? null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState("");
  // Where a save left the form, above the buttons and not an error (the
  // signal made and saved, the step not yet).
  const [formStatus, setFormStatus] = useState("");
  const [saving, setSaving] = useState(false);
  // Send test (a step that sends somewhere: a delivery's role): while it's
  // out. What came back is a notification.
  const [testing, setTesting] = useState(false);
  const testable = editor !== null && STEP_KINDS[target.kind].role === STEP_ROLE.DELIVERY;
  const notify = useNotification();
  // Pressed Save with something still to fill in: the empty fields say so.
  const [tried, setTried] = useState(false);
  const { noun, one } = STEP_KINDS[target.kind];
  const editing = target.step !== undefined;
  const saveWords = stepSaveOf(editing);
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

  /** The form as it would save (a step, or its kind's own save), or null
   * after flagging what's still to fill in. */
  function ready(): FormState | null {
    if (form?.body || form?.save) return form;
    setTried(true);
    focusFirst([...(form?.check.required ?? []), ...Object.keys(form?.check.problems ?? {})]);
    return null;
  }

  /** Move the focus to the first of `fields` in the form's order, once the
   * form has drawn with their messages, which can open a closed Advanced to
   * show one (or put a line where a save said to look): before then the box
   * isn't there to take the focus. */
  function focusFirst(fields: string[]) {
    flaggedIds.current = new Set(fields.map((field) => `${FORM_ID}-${field}`));
    setFocusFlagged((count) => count + 1);
  }

  /** The step, or the watch it's added to, was deleted elsewhere: nothing
   * here can save, so the drawer closes, says so, and the page moves on. */
  function gone() {
    onClose();
    notify({ title: deletedTitle(target.step ? stepTitle(target.number) : watchName) });
    if (onGone) onGone();
    else router.refresh();
  }

  /** A refusal's messages: under their fields, the rest above the buttons. */
  function refused(body: unknown, message: string) {
    const found = stepFieldErrors(fieldErrors(body), editor?.fields ?? [], editor?.maps ?? []);
    setErrors(found.fields);
    setFormError(found.other ?? (Object.keys(found.fields).length ? "" : message));
  }

  async function save(event: FormEvent) {
    event.preventDefault();
    const state = ready();
    if (!state) return;
    // What the last save said was about what was sent then.
    setErrors({});
    setFormError("");
    setFormStatus("");
    if (state.save) {
      setSaving(true);
      const outcome = await state.save();
      setSaving(false);
      showOutcome(outcome);
      return;
    }
    const body = state.body;
    if (!body) return;
    setSaving(true);
    const res = target.step
      ? await watchActions.editStep(target.step.id, body)
      : await watchActions.addStep(watchId, body, target.rank);
    setSaving(false);
    if (redirectIfUnauthenticated(res)) return;
    if (isGone(res)) return gone();
    if (res.status !== RESULT.OK) {
      refused(res.body, res.message);
      return;
    }
    // The step appearing or changing in the list is the confirmation.
    onClose();
    router.refresh();
  }

  /** What a kind's own save came back with: saved, the page read again; or
   * its messages under their fields and above the buttons. */
  function showOutcome(outcome: SaveOutcome) {
    if (outcome.saved) {
      onClose();
      router.refresh();
      return;
    }
    if (outcome.gone) return gone();
    setErrors(outcome.fields ?? {});
    setFormError(outcome.error ?? "");
    setFormStatus(outcome.status ?? "");
    if (outcome.focus) focusFirst([outcome.focus]);
    if (outcome.refresh) router.refresh();
  }

  /** Send what the step would send, as typed (a saved one's masked
   * secrets kept by its id), and say what came back. */
  async function sendTest() {
    if (form?.testOff) return;
    setFormError("");
    const body = ready()?.body;
    if (!body) return;
    setTesting(true);
    const res = await watchActions.testStep(watchId, body, target.step?.id);
    setTesting(false);
    if (redirectIfUnauthenticated(res)) return;
    // The step it names isn't on the watch any more (refused under its `id`).
    if (isGone(res) || (res.status === RESULT.ERROR && target.step && fieldErrors(res.body)[TESTED_STEP] !== undefined)) return gone();
    if (res.status !== RESULT.OK) {
      refused(res.body, res.message);
      return;
    }
    notify(testNotice(res.data));
  }

  const busy = saving || testing;
  // The footer says only what no field can, above the buttons: a refusal of
  // the whole step, or a status its save left it in; a test's result is a
  // notification.
  const note = formError ? (
    <p role="alert" className="text-danger">
      {formError}
    </p>
  ) : formStatus ? (
    // Read out by the note's own line, which is always there.
    <p className="text-muted">{formStatus}</p>
  ) : null;
  const testOff = form?.testOff ?? null;
  const secondary =
    testable && !refusal ? (
      // Off but reachable: its tooltip says why to a mouse and a keyboard, and
      // the form's own line saying it describes it (read out, and on a phone).
      <Tooltip content={testOff?.reason}>
        <Button
          type="button"
          variant="outline"
          onClick={() => void sendTest()}
          loading={testing}
          disabled={saving}
          aria-disabled={testOff ? true : undefined}
          aria-describedby={testOff ? `${FORM_ID}-${testOff.describedBy}` : undefined}
          className={testOff ? "opacity-50" : undefined}
        >
          {testing ? "Sending…" : "Send test"}
        </Button>
      </Tooltip>
    ) : null;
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
        <FormActions note={note} secondary={secondary}>
          <Button type="button" variant="outline" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          {!refusal && (
            <Button type="submit" form={FORM_ID} loading={saving} disabled={testing}>
              {saving ? saveWords.busy : saveWords.label}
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
              place={
                target.step
                  ? { stepId: target.step.id, rank: target.number - 1 }
                  : { insertAt: target.number - 1, atEnd: target.rank === undefined }
              }
              prior={prior}
              errors={{ ...required, ...errors }}
              idPrefix={FORM_ID}
              autoFocus={!editing}
              onState={setForm}
              onGone={gone}
              onEdited={(fields) => {
                setErrors((current) => withoutEdited(current, fields));
                // A refusal is for what was sent, as Settings' drawer clears it.
                setFormError("");
                setFormStatus("");
              }}
            />
          )}
        </fieldset>
      </form>
    </Drawer>
  );
}
