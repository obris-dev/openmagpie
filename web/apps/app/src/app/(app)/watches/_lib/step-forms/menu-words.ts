/** A step's controls, as they read on the watch page's rows and the step's
 * own page (DESIGN.md, "Editing a watch's steps"). */
export const STEP_MENU = {
  EDIT: "Edit",
  ADD_ABOVE: "Add step above",
  ADD_BELOW: "Add step below",
  MOVE_UP: "Move step up",
  MOVE_DOWN: "Move step down",
  REMOVE: "Remove step",
} as const;

/** The toasts' titles when a step's move or removal doesn't save. */
export const MOVE_REFUSED = "Couldn't move the step";
export const REMOVE_FAILED = "Couldn't remove the step";
