"use client";

import { useState, type ComponentType } from "react";
import type { StepWrite } from "@magpie/api-utils";
import { WatchActionKindSchema, type WatchActionKind } from "@magpie/schema";

import {
  BOWER_FORM,
  EXTRACT_FORM,
  FILTER_FORM,
  LOG_FORM,
  WEBHOOK_FORM,
  editedFields,
  type StepConfig,
  type StepForm,
} from "../../_lib/step-forms";
import { BowerFields } from "./bower-fields";
import { bowerSave } from "./bower-save";
import { ExtractFields } from "./extract-fields";
import { FilterFields } from "./filter-fields";
import { LogFields } from "./log-fields";
import { WebhookFields } from "./webhook-fields";
import type { FieldsProps, FormState, OwnSave, SaveContext, StepEditorProps } from "./view";

export type { FormState, SaveOutcome, StepEditorProps } from "./view";

/** A kind's form for the step drawer: where it stands before anything is
 * typed (`start`), and its fields (`Fields`), which hold their own values
 * and report where the form stands on each change. */
export type StepEditor = {
  start: (prior?: StepConfig) => FormState;
  /** The settings its fields show an error under (the form's own list). */
  fields: readonly string[];
  /** Its settings that are maps, whose refusals keep the entry's key. */
  maps: readonly string[];
  /** A saved step's settings it can't show (none: it can be edited). */
  unreadable: (prior?: StepConfig) => string[];
  /** Whether its drawer has Send a test: a step that sends somewhere (the
   * server tests a step whose kind sends; a webhook and an OpenBower step). */
  sendsTest: boolean;
  Fields: ComponentType<StepEditorProps>;
};

/** What an editor adds to its form: whether its drawer has Send a test, and
 * its own save (`save`: for values that save some other way than as a step,
 * an OpenBower step's new signal), run in place of the step save. */
type EditorOptions<D> = { sendsTest: boolean; save?: OwnSave<D> };

/** A kind's pure form and its fields as one editor: its values stay typed in
 * here, and the drawer sees only where the form stands. `write` makes the
 * step the contract takes from the kind's settings, its kind written in, so a
 * kind and its settings can't be paired wrong. */
function editor<D, C>(
  form: StepForm<D, C>,
  Fields: ComponentType<FieldsProps<D>>,
  write: (config: C) => StepWrite,
  { sendsTest, save }: EditorOptions<D>,
): StepEditor {
  /** Where the form stands at `values`: its step to save, or its own save
   * ready to run with `context` (the drawn fields' watch, place and values). */
  const state = (values: D, prior?: StepConfig, context?: SaveContext<D>): FormState => {
    const check = form.check(values);
    const ready = check.required.length === 0 && Object.keys(check.problems).length === 0;
    const own = save?.(values) ?? null;
    // Before the fields are drawn there's no context: a form starts as a plain step.
    if (own && !context) throw new Error("A step form can't start on its own save");
    return {
      body: ready && !own ? write(form.toConfig(values, prior)) : null,
      save: ready && own && context ? () => own(context) : null,
      check,
      testOff: form.testOff?.(values) ?? null,
    };
  };
  const initial = (prior?: StepConfig) => (prior ? form.fromConfig(prior) : form.empty());
  function StepFields({ watchId, place, prior, errors, idPrefix, autoFocus, onState, onEdited, onGone }: StepEditorProps) {
    const [values, setValues] = useState<D>(() => initial(prior));
    function apply(next: D) {
      setValues(next);
      onState(state(next, prior, { watchId, place, apply }));
    }
    return (
      <Fields
        values={values}
        onChange={(next) => {
          const edited = editedFields(form, values, next);
          apply(next);
          if (edited.length) onEdited(edited);
        }}
        errors={{ ...form.check(values).problems, ...errors }}
        idPrefix={idPrefix}
        autoFocus={autoFocus}
        watchId={watchId}
        place={place}
        onGone={onGone}
      />
    );
  }
  return {
    start: (prior) => state(initial(prior), prior),
    fields: form.fields,
    maps: form.maps ?? [],
    unreadable: (prior) => (prior && form.unreadable ? form.unreadable(prior) : []),
    sendsTest,
    Fields: StepFields,
  };
}

/** Each kind's editor, or null where it has none yet: listed greyed in the Add
 * a step menu, with no Edit on its steps. Typed over the generated kind enum,
 * so a kind added to the contract fails the type check until it's listed. */
export const STEP_EDITORS: Record<WatchActionKind, StepEditor | null> = {
  semantic_filter: editor(FILTER_FORM, FilterFields, (config) => ({ kind: "semantic_filter", config }), {
    sendsTest: false,
  }),
  extract: editor(EXTRACT_FORM, ExtractFields, (config) => ({ kind: "extract", config }), { sendsTest: false }),
  webhook: editor(WEBHOOK_FORM, WebhookFields, (config) => ({ kind: "webhook", config }), { sendsTest: true }),
  bower: editor(BOWER_FORM, BowerFields, (config) => ({ kind: "bower", config }), { sendsTest: true, save: bowerSave }),
  log: editor(LOG_FORM, LogFields, (config) => ({ kind: "log", config }), { sendsTest: false }),
};

/** A step's kind, typed, when it has an editor (so its drawer can open), or
 * null (no Edit): a kind outside the contract (a plugin's step) among them. */
export function editableKind(kind: string): WatchActionKind | null {
  const known = WatchActionKindSchema.safeParse(kind);
  return known.success && STEP_EDITORS[known.data] ? known.data : null;
}
