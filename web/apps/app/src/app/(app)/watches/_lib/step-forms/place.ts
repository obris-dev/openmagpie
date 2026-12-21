/** Which step a form is for: a new one going in at `insertAt` (its 0-based
 * place; the steps from there move down one as it's saved), or saved step
 * `stepId` at `rank` (its 0-based place; editing moves nothing). A new step
 * has no id until it's saved; a saved one is addressed by its id, since
 * places change. Either way, the steps before it are those ranked below its
 * place, and only they give it values. `atEnd`: a new one added after the
 * last step (its save names no place, so it stays last whatever was added
 * meanwhile). */
export type StepPlace =
  | { insertAt: number; atEnd?: boolean; stepId?: undefined; rank?: undefined }
  | { stepId: string; rank: number; insertAt?: undefined; atEnd?: undefined };

/** Where a new step goes, as a request names it: its place, or null when it
 * goes last (named nowhere, so it stays last). A saved step has none: it's
 * addressed by its id. */
export function newStepRank(place: StepPlace): number | null {
  if (place.stepId !== undefined) return null;
  return place.atEnd ? null : place.insertAt;
}
