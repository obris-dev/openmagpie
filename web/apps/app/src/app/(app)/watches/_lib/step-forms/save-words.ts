/** The step drawer's main button, by whether it adds a step or saves one,
 * and the verb that words pointing at it use ("when you add the step"), so
 * the button and what's said of it never drift apart. */
export const STEP_SAVE = {
  add: { label: "Add step", busy: "Adding…", verb: "add" },
  save: { label: "Save step", busy: "Saving…", verb: "save" },
} as const;
export type StepSave = (typeof STEP_SAVE)[keyof typeof STEP_SAVE];

/** The button for a saved step (`editing`) or a new one. */
export function stepSaveOf(editing: boolean): StepSave {
  return editing ? STEP_SAVE.save : STEP_SAVE.add;
}
