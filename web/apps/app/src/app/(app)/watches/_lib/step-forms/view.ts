import type { FormCheck } from "@/app/_lib/form-check";

/** A step's settings as its API carries them (one kind's config). */
export type StepConfig = Record<string, unknown>;


/** One kind's form as pure functions over its values (`D`, the fields as
 * typed): empty for a new step, filled from a saved one, turned back into
 * settings, and checked. The write side of the step registry (`_lib/steps`
 * is the read side); its fields are a component in `_components/step-forms`. */
export type StepForm<D, C = StepConfig> = {
  /** The settings its fields show an error under; a refusal of any other is
   * said above the buttons. A nested one maps to the field above it
   * (`engine.kind` to `engine`), one in a list's row keeps its row's path
   * (`fields[1].name`), so it lands on that row. */
  fields: readonly string[];
  /** The field each value shows under, so editing a value clears the
   * server's message under its field. */
  fieldOf: Record<keyof D, string>;
  empty(): D;
  /** A saved step's values, from the settings the API sends. */
  fromConfig(config: StepConfig): D;
  /** The settings to save. Keys the form doesn't show are kept from `prior`. */
  toConfig(values: D, prior?: StepConfig): C;
  check(values: D): FormCheck;
  /** The settings under its Advanced section that are off their default, in a
   * word or two each ("Skips linked articles"). */
  changed(values: D): string[];
  /** Its settings that are maps (`fields`, key to input): a refusal inside an
   * entry keeps the entry's key (`fields.who`), for the row saved as it. */
  maps?: readonly string[];
  /** The settings of a saved step it can't show (a value the server knows
   * and the app doesn't yet), in the words the form labels them with. Any at
   * all and the step isn't edited here: guessing a value for them would
   * change or drop them on save. */
  unreadable?(config: StepConfig): string[];
  /** Why Send a test can't be sent yet (null: it can). */
  testOff?(values: D): TestOff | null;
};

/** Why a form's Send a test can't be sent yet: its words (the button's
 * tooltip), and the line in the form that says it (`describedBy`, its id
 * after the form's prefix), which the button is described by. */
export type TestOff = { reason: string; describedBy: string };
