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
import { ExtractFields } from "./extract-fields";
import { FilterFields } from "./filter-fields";
import { LogFields } from "./log-fields";
import { WebhookFields } from "./webhook-fields";
import type { FieldsProps, FormState, StepEditorProps } from "./view";

export type { FormState, StepEditorProps } from "./view";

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

/** A kind's pure form and its fields as one editor: its values stay typed in
 * here, and the drawer sees only where the form stands. `write` makes the
 * step the contract takes from the kind's settings, its kind written in, so a
 * kind and its settings can't be paired wrong. */
function editor<D, C>(
  form: StepForm<D, C>,
  Fields: ComponentType<FieldsProps<D>>,
  write: (config: C) => StepWrite,
  { sendsTest }: { sendsTest: boolean },
): StepEditor {
  const state = (values: D, prior?: StepConfig): FormState => {
    const check = form.check(values);
    const ready = check.required.length === 0 && Object.keys(check.problems).length === 0;
    return { body: ready ? write(form.toConfig(values, prior)) : null, check };
  };
  const initial = (prior?: StepConfig) => (prior ? form.fromConfig(prior) : form.empty());
  function StepFields({ watchId, place, prior, errors, idPrefix, autoFocus, onState, onEdited }: StepEditorProps) {
    const [values, setValues] = useState<D>(() => initial(prior));
    return (
      <Fields
        values={values}
        onChange={(next) => {
          const edited = editedFields(form, values, next);
          setValues(next);
          onState(state(next, prior));
          if (edited.length) onEdited(edited);
        }}
        errors={{ ...form.check(values).problems, ...errors }}
        idPrefix={idPrefix}
        autoFocus={autoFocus}
        watchId={watchId}
        place={place}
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
  bower: editor(BOWER_FORM, BowerFields, (config) => ({ kind: "bower", config }), { sendsTest: true }),
  log: editor(LOG_FORM, LogFields, (config) => ({ kind: "log", config }), { sendsTest: false }),
};

/** A step's kind, typed, when it has an editor (so its drawer can open), or
 * null (no Edit): a kind outside the contract (a plugin's step) among them. */
export function editableKind(kind: string): WatchActionKind | null {
  const known = WatchActionKindSchema.safeParse(kind);
  return known.success && STEP_EDITORS[known.data] ? known.data : null;
}
