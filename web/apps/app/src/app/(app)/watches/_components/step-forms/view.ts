import type { FormCheck, StepConfig } from "../../_lib/step-forms";

/** What a kind's fields take: its values, a way to change them, the messages
 * to show under each, and a prefix for their ids. */
export type FieldsProps<D> = {
  values: D;
  onChange: (values: D) => void;
  errors: Partial<Record<string, string>>;
  idPrefix: string;
};

/** Where a kind's form stands: the settings to save (null until they can be),
 * and what's missing or wrong. */
export type FormState = { config: StepConfig | null; check: FormCheck };

/** A kind's fields, ready for the step drawer: they hold their own values,
 * start from `prior` (a saved step's settings) or empty, show `errors` (the
 * server's) with their own, and report where the form stands through
 * `onState` on each change. */
export type StepEditorProps = {
  prior?: StepConfig;
  errors: Record<string, string>;
  idPrefix: string;
  onState: (state: FormState) => void;
};
