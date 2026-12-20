import type { StepWrite } from "@magpie/api-utils";

import type { FormCheck } from "@/app/_lib/form-check";

import type { StepConfig, TestOff } from "../../_lib/step-forms";

/** Which step the form is for: a new one going in at `insertAt` (its 0-based
 * place; the steps from there move down one as it's saved, so they're
 * numbered as they'll be), or saved step `stepId` at `rank` (its 0-based
 * place; editing moves nothing). A new step has no id until it's saved; a
 * saved one is addressed by its id, since places change. Either way, the
 * steps before it are those ranked below its place. `atEnd`: a new one added
 * after the last step (its save names no place, so it stays last whatever
 * was added meanwhile). */
export type StepPlace =
  | { insertAt: number; atEnd?: boolean; stepId?: undefined; rank?: undefined }
  | { stepId: string; rank: number; insertAt?: undefined; atEnd?: undefined };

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
  /** The step (or its watch) was deleted elsewhere, as a read the fields make
   * found: the drawer closes and says so. */
  onGone: () => void;
};

/** What a kind's own save came back with: saved (the drawer closes and
 * the page reads again), or not, with what to show: messages under its fields
 * (`fields`), above the buttons an error (`error`) or a status the form is in
 * (`status`, not an error), the field that takes the focus (`focus`, where
 * the save put something to look at), whether the page behind should read
 * again (`refresh`: something may have been saved), and whether the step (or
 * its watch) was deleted elsewhere (`gone`: the drawer closes and says so). */
export type SaveOutcome =
  | { saved: true }
  | {
      saved: false;
      fields?: Record<string, string>;
      error?: string;
      status?: string;
      focus?: string;
      refresh?: boolean;
      gone?: boolean;
    };

/** What a kind's own save runs with: the watch, the step's place, and a way
 * to set the form's values from what came back. */
export type SaveContext<D> = { watchId: string; place: StepPlace; apply: (next: D) => void };

/** A kind's own save for its values, run in place of a step save, or null
 * when they save as a plain step (`StepEditorOptions.save`). */
export type OwnSave<D> = (values: D) => ((context: SaveContext<D>) => Promise<SaveOutcome>) | null;

/** Where a kind's form stands: the step to save, its kind and settings as the
 * contract takes them, or its own save in place of that (`save`: ready to run;
 * one of the two, null until it can be saved), what's missing or wrong, and
 * why Send a test can't be sent yet (`testOff`). */
export type FormState = {
  body: StepWrite | null;
  save: (() => Promise<SaveOutcome>) | null;
  check: FormCheck;
  testOff: TestOff | null;
};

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
  /** As `FieldsProps.onGone`. */
  onGone: () => void;
};
