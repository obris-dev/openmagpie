import { RESULT, fieldErrors, type ApiResult } from "@magpie/api-utils";
import { StepOutOfOrderResponseSchema } from "@magpie/schema";

/** A step's menu, as its items read (DESIGN.md, "Editing a watch's steps"). */
export const STEP_MENU = {
  ADD_ABOVE: "Add step above",
  ADD_BELOW: "Add step below",
  MOVE_UP: "Move step up",
  MOVE_DOWN: "Move step down",
  REMOVE: "Remove step",
} as const;

/** The toast's title when a move doesn't save. */
export const MOVE_REFUSED = "Couldn't move the step";

/** Which ways the step at `index` (0-based) of a chain of `length` can move
 * a place: the first has no up, the last no down. */
export function movesOf(index: number, length: number): { up: boolean; down: boolean } {
  return { up: index > 0, down: index < length - 1 };
}

/** The rank (0-based, its place once moved) a drop of the step at `from`
 * into gap `gap` asks for: gap 0 is above the first step, gap N below the
 * last. Null for the step's own two gaps, where it would stay put. */
export function rankForGap(from: number, gap: number): number | null {
  if (gap === from || gap === from + 1) return null;
  return gap < from ? gap : gap - 1;
}

/** `steps` with step `id` at `rank` and the steps between shifted by one, as
 * the server renumbers them: what the list shows while the move saves. */
export function reordered<T extends { id: string }>(steps: readonly T[], id: string, rank: number): T[] {
  const moving = steps.find((step) => step.id === id);
  if (!moving) throw new Error(`reordered: no step ${id} in the chain`);
  const rest = steps.filter((step) => step.id !== id);
  return [...rest.slice(0, rank), moving, ...rest.slice(rank)];
}

/** The steps a refused move names (in the way of the order it asked for),
 * by id; none for any other failure. */
export function refusedSteps(res: ApiResult<unknown>): string[] {
  if (res.status !== RESULT.ERROR) return [];
  const refusal = StepOutOfOrderResponseSchema.safeParse(res.body);
  return refusal.success ? (refusal.data.steps ?? []).map((step) => step.id) : [];
}

/** What a move that didn't save says under its toast's title: the server's
 * words (a refused order, a concurrent change), or a rank past the end said
 * under `rank`, which carries no `detail`. */
export function moveFailure(res: Extract<ApiResult<unknown>, { status: typeof RESULT.ERROR }>): string {
  return fieldErrors(res.body).rank ?? res.message;
}
