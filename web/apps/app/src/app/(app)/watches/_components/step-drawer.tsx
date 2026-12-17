"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { RESULT, fieldErrors, watchActions } from "@magpie/api-utils";
import type { WatchActionKind } from "@magpie/schema";
import { Button, Drawer, FormActions, MetaLine } from "@magpie/ui";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { withoutEdited } from "@/app/_lib/form-check";
import { REQUIRED } from "@/app/_lib/form-copy";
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

  async function save(event: FormEvent) {
    event.preventDefault();
    if (!form?.body) {
      setTried(true);
      flaggedIds.current = new Set(
        [...(form?.check.required ?? []), ...Object.keys(form?.check.problems ?? {})].map((field) => `${FORM_ID}-${field}`),
      );
      // Focused once the form has drawn with its "Required" messages, which
      // can open a closed Advanced to show one: before then the box isn't
      // there to take the focus.
      setFocusFlagged((count) => count + 1);
      return;
    }
    setSaving(true);
    const body = form.body;
    const res = target.step
      ? await watchActions.editStep(target.step.id, body)
      : await watchActions.addStep(watchId, body, target.rank);
    setSaving(false);
    if (redirectIfUnauthenticated(res)) return;
    if (res.status !== RESULT.OK) {
      const refused = stepFieldErrors(fieldErrors(res.body), editor?.fields ?? [], editor?.maps ?? []);
      setErrors(refused.fields);
      setFormError(refused.other ?? (Object.keys(refused.fields).length ? "" : res.message));
      return;
    }
    // The step appearing or changing in the list is the confirmation.
    onClose();
    router.refresh();
  }

  // The footer says only what no field can: a refusal of the whole step.
  const note = formError ? (
    <p role="alert" className="text-danger">
      {formError}
    </p>
  ) : null;
  const required = tried ? Object.fromEntries((form?.check.required ?? []).map((field) => [field, REQUIRED])) : {};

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
            { key: "watch", content: watchName },
            { key: "step", content: `Step ${target.number}` },
          ]}
        />
      }
      title={editing ? `Edit ${noun}` : `Add ${one}`}
      footer={
        <FormActions note={note}>
          <Button type="button" variant="outline" onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          {!refusal && (
            <Button type="submit" form={FORM_ID} loading={saving}>
              {editing ? (saving ? "Saving…" : "Save step") : saving ? "Adding…" : "Add step"}
            </Button>
          )}
        </FormActions>
      }
    >
      <form id={FORM_ID} onSubmit={(event) => void save(event)} noValidate>
        {/* Off while saving: what's sent was read when it was pressed. */}
        <fieldset disabled={saving} className="min-w-0">
          {refusal ? (
            <p className="text-sm text-muted">{refusal}</p>
          ) : editor && (
            <editor.Fields
              watchId={watchId}
              place={target.step ? { stepId: target.step.id } : { insertAt: target.number - 1 }}
              prior={prior}
              errors={{ ...required, ...errors }}
              idPrefix={FORM_ID}
              autoFocus={!editing}
              onState={setForm}
              onEdited={(fields) => setErrors((current) => withoutEdited(current, fields))}
            />
          )}
        </fieldset>
      </form>
    </Drawer>
  );
}
