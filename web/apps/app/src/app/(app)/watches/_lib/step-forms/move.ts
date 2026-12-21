import { RESULT, fieldErrors, type ApiResult } from "@magpie/api-utils";
import { StepOutOfOrderResponseSchema } from "@magpie/schema";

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

/** A move made on the watch page, laid over the last read until a read
 * that has it lands: `saved` once the server took it. `key` is its turn. */
export type PendingMove = { key: number; id: string; rank: number; saved: boolean };

/** The watch's steps as the page shows them: the last read, with the moves
 * not yet in a read made over it in turn. A move whose step is gone from the
 * read is passed over (its save answers that it's gone); a rank past the end
 * lands last. */
export function shownSteps<T extends { id: string }>(steps: readonly T[], moves: readonly PendingMove[]): T[] {
  return moves.reduce<T[]>(
    (shown, move) =>
      shown.some((step) => step.id === move.id) ? reordered(shown, move.id, Math.min(move.rank, shown.length - 1)) : shown,
    [...steps],
  );
}

/** The moves still shown once the move `failed` didn't save: it and the moves
 * made after it, up to `upTo` (each made over it), go back. */
export function withoutFailed(moves: readonly PendingMove[], failed: number, upTo: number): PendingMove[] {
  return moves.filter((move) => move.key < failed || move.key > upTo);
}

/** What a refused move says, numbering the steps as the list shows them once
 * it's put back (`steps`, each with its name: "Step 2: Filter"): the step
 * takes values from a step that would then run after it, or steps that take
 * its values would then run before it. The server's own words when its
 * refusal doesn't fit either (or names a step the list doesn't have). */
export function moveRefusal(
  steps: readonly { id: string; name: string }[],
  id: string,
  rank: number,
  res: Extract<ApiResult<unknown>, { status: typeof RESULT.ERROR }>,
): string {
  const named = refusedSteps(res);
  const moving = steps.find((step) => step.id === id);
  const inWay = steps.filter((step) => named.includes(step.id));
  if (!moving || inWay.length === 0 || inWay.length !== named.length) return moveFailure(res);
  const order = reordered(steps, id, rank);
  const placeOf = (stepId: string) => order.findIndex((step) => step.id === stepId);
  const after = (step: { id: string }) => placeOf(step.id) > placeOf(id);
  const names = listed(inWay.map((step) => step.name));
  const several = inWay.length > 1;
  if (inWay.every(after)) {
    return (
      `${moving.name} takes values from ${names}, which ${several ? "have" : "has"} to run before it. ` +
      "To move it there, first change what it sends."
    );
  }
  if (!inWay.some(after)) {
    return (
      `${names} ${several ? "take" : "takes"} values from ${moving.name}, which has to run before ${several ? "them" : "it"}. ` +
      `To move it there, first change what ${several ? "they send" : "it sends"}.`
    );
  }
  return moveFailure(res);
}

function listed(names: string[]): string {
  return names.length <= 1 ? (names[0] ?? "") : `${names.slice(0, -1).join(", ")} and ${names.at(-1)}`;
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
