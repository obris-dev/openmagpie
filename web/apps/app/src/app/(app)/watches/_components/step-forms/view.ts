import type { StepWrite } from "@magpie/api-utils";

import type { FormCheck, StepConfig } from "../../_lib/step-forms";

/** What a kind's fields take: its values, a way to change them, the messages
 * to show under each, and a prefix for their ids. */
export type FieldsProps<D> = {
  values: D;
  onChange: (values: D) => void;
  errors: Partial<Record<string, string>>;
  idPrefix: string;
  /** A new step: its first field takes the focus as the drawer opens. */
  autoFocus: boolean;
  /** The watch the step is on (a form that lists what the step can take reads
   * it from there). */
  watchId: string;
  /** A new step's place among the others (0-based), the ones from there
   * moving down one as it's saved; null when editing. */
  insertAt: number | null;
};

/** Where a kind's form stands: the step to save, its kind and settings as the
 * contract takes them (null until it can be saved), and what's missing or
 * wrong. */
export type FormState = { body: StepWrite | null; check: FormCheck };

/** A kind's fields, ready for the step drawer: they hold their own values,
 * start from `prior` (a saved step's settings) or empty, show `errors` (the
 * server's) with their own, and report where the form stands through
 * `onState` on each change. */
export type StepEditorProps = {
  watchId: string;
  /** A new step's place among the others (0-based), the ones from there
   * moving down one as it's saved; null when editing. */
  insertAt: number | null;
  prior?: StepConfig;
  errors: Record<string, string>;
  idPrefix: string;
  /** A new step: its first field takes the focus as the drawer opens. */
  autoFocus: boolean;
  onState: (state: FormState) => void;
  /** The fields an edit changed, so the drawer drops the server's message
   * under each (it was about the old value). */
  onEdited: (fields: string[]) => void;
};
