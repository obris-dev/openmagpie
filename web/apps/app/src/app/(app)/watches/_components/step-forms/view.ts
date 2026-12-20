import type { StepWrite } from "@magpie/api-utils";

import type { FormCheck } from "@/app/_lib/form-check";

import type { StepConfig } from "../../_lib/step-forms";

/** Which step the form is for: a new one going in at `insertAt` (its 0-based
 * place; the steps from there move down one as it's saved, so they're
 * numbered as they'll be), or saved step `stepId` at `rank` (its 0-based
 * place; editing moves nothing). A new step has no id until it's saved; a
 * saved one is addressed by its id, since places change. Either way, the
 * steps before it are those ranked below its place. */
export type StepPlace =
  | { insertAt: number; stepId?: undefined; rank?: undefined }
  | { stepId: string; rank: number; insertAt?: undefined };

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
  place: StepPlace;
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
  place: StepPlace;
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
