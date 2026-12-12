"use client";

import { useState, type ComponentType } from "react";
import type { WatchActionKind } from "@magpie/schema";

import { FILTER_FORM, type StepConfig, type StepForm } from "../../_lib/step-forms";
import { FilterFields } from "./filter-fields";
import type { FieldsProps, FormState, StepEditorProps } from "./view";

export type { FormState, StepEditorProps } from "./view";

/** A kind's form for the step drawer: where it stands before anything is
 * typed (`start`), and its fields (`Fields`), which hold their own values
 * and report where the form stands on each change. */
export type StepEditor = {
  start: (prior?: StepConfig) => FormState;
  /** The settings its fields show an error under (the form's own list). */
  fields: readonly string[];
  Fields: ComponentType<StepEditorProps>;
};

/** A kind's pure form and its fields as one editor: its values stay typed in
 * here, and the drawer sees only where the form stands. */
function editor<D>(form: StepForm<D>, Fields: ComponentType<FieldsProps<D>>): StepEditor {
  const state = (values: D, prior?: StepConfig): FormState => {
    const check = form.check(values);
    const ready = check.required.length === 0 && Object.keys(check.problems).length === 0;
    return { config: ready ? form.toConfig(values, prior) : null, check };
  };
  const initial = (prior?: StepConfig) => (prior ? form.fromConfig(prior) : form.empty());
  function StepFields({ prior, errors, idPrefix, onState }: StepEditorProps) {
    const [values, setValues] = useState<D>(() => initial(prior));
    return (
      <Fields
        values={values}
        onChange={(next) => {
          setValues(next);
          onState(state(next, prior));
        }}
        errors={{ ...form.check(values).problems, ...errors }}
        idPrefix={idPrefix}
      />
    );
  }
  return { start: (prior) => state(initial(prior), prior), fields: form.fields, Fields: StepFields };
}

/** Each kind's editor, or null where it has none yet: listed greyed in the Add
 * a step menu, with no Edit on its steps. Typed over the generated kind enum,
 * so a kind added to the contract fails the type check until it's listed. */
export const STEP_EDITORS: Record<WatchActionKind, StepEditor | null> = {
  semantic_filter: editor(FILTER_FORM, FilterFields),
  extract: null,
  webhook: null,
  bower: null,
  log: null,
};

/** A kind's editor, or null for one without (a plugin's step among them). */
export function stepEditor(kind: string): StepEditor | null {
  return kind in STEP_EDITORS ? STEP_EDITORS[kind as WatchActionKind] : null;
}
