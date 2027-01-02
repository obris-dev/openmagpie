import { ADD_ASK, type AddAsk } from "@magpie/api-utils";
import { ACTION_KIND_FACTS, type WatchActionKind } from "@magpie/schema";
import { formatCount } from "@magpie/ui";

import type { StepConfig, StepForm } from "./view";

export type { StepConfig, StepForm, TestOff } from "./view";
export { newStepRank, type StepPlace } from "./place";
export { MOVE_REFUSED, REMOVE_FAILED, STEP_MENU } from "./menu-words";
export {
  moveFailure,
  moveRefusal,
  movesOf,
  rankForGap,
  refusedSteps,
  reordered,
  shownSteps,
  withoutFailed,
  type PendingMove,
} from "./move";
export { STEP_SAVE, stepSaveOf, type StepSave } from "./save-words";
export { choiceOf, choiceValue } from "./engine";
export { FILTER_FIELD, FILTER_FORM, type FilterValues } from "./filter";
export {
  EXTRACT_FIELD,
  EXTRACT_FORM,
  EXTRACT_INSTRUCTIONS_MAX,
  EXTRACT_MAX_FIELDS,
  FIELD_DESCRIPTION_MAX,
  ROW_PART,
  fieldRow,
  rowPath,
  type ExtractValues,
  type FieldRow,
} from "./extract";
export { FIELD_NAME_MAX, checkLabels, checkNames, fieldKey, rowKey, type NamedRow } from "./keys";
export {
  CONNECT_MAYBE_MADE,
  CONNECT_OUTCOME,
  NEW_COLUMN_NAME_MAX,
  NEW_SIGNAL_NAME_MAX,
  NEW_SIGNAL_START,
  NOT_CONNECTED,
  NOT_READ,
  SIGNAL_MADE_ID,
  STEP_SIGNAL_FIELD,
  TEST_ONCE_MADE,
  connectOutcome,
  connectPlace,
  madeWhen,
  newColumnPath,
  newSignalRefusal,
  newSignalWrite,
  notReadWords,
  notSavedWords,
  readyAgain,
  startedFrom,
  startingWrite,
  withColumns,
  withConnectionProblem,
  type ConnectOutcome,
  type NewColumn,
  type NewSignal,
  type NewSignalWrite,
} from "./new-signal";
export {
  COLUMNS_FULL,
  DELIVERY_FIELD,
  DELIVERY_MAP,
  LIST_PART,
  MAP_ROW_WORDS,
  ROW_SHAPE,
  listRowPath,
  deliveryRowPath,
  mapRows,
  rowErrorOf,
  unknownShape,
  type InputRowsSpec,
  type ListPart,
  type RowShape,
  type RowWords,
  type RowsSpec,
  DIGEST_MAX_SECONDS,
  DIGEST_MIN_SECONDS,
  ITEM_FIELDS_HEADING,
  DELIVERY_MAX_FIELDS,
  START_EVERY,
  START_FIELDS,
  addAllColumns,
  inputGroups,
  inputRow,
  mapRowPath,
  sameSource,
  sourceField,
  sourceLabel,
  stepHeading,
  type DeliveryMap,
  unreadableDelivery,
  type DeliveryValues,
  checkDelivery,
  deliveryConfig,
  deliveryOf,
  cadenceConfig,
  cadenceOf,
  checkCadence,
  type Cadence,
  type InputRow,
} from "./delivery";
export { LOG_FIELD, LOG_FORM, LOG_LIST_HEADING, LOG_PREFIX, LOG_ROWS, type LogValues } from "./log";
export {
  SLACK_FIELD,
  SLACK_FIELDS_MAX,
  SLACK_FORM,
  SLACK_LIST_HEADING,
  SLACK_MESSAGE_MAX,
  SLACK_NO_LINES,
  SLACK_POST_TO,
  SLACK_ROWS,
  type RecipientPick,
  type SlackValues,
} from "./slack";
export {
  BOWER_FIELD,
  BOWER_FORM,
  BOWER_LIST_HEADING,
  addedRows,
  columnFill,
  columnSourcePath,
  goneColumns,
  presetSource,
  rowsForSignal,
  withNewSignal,
  withNotConnected,
  withSavedSignal,
  withSignal,
  sourceText,
  unfilledColumns,
  type BowerValues,
  type ColumnFill,
} from "./bower";
export {
  OWN_URL,
  WEBHOOK_FIELD,
  WEBHOOK_FORM,
  WEBHOOK_LIST_HEADING,
  WEBHOOK_ROWS,
  sendsToSaved,
  unreadableWebhook,
  type WebhookValues,
} from "./webhook";

/** How many steps a watch holds: the server's `PATH_MAX_ACTIONS` (the
 * contract's `WatchInput.actions` max, which a test holds this to). */
export const PATH_MAX_ACTIONS = 128;

/** The fields whose values differ between `before` and `after`. */
export function editedFields<D>(form: Pick<StepForm<D, unknown>, "fieldOf">, before: D, after: D): string[] {
  const keys = Object.keys(form.fieldOf) as (keyof D)[];
  return keys.filter((key) => before[key] !== after[key]).map((key) => form.fieldOf[key]);
}

/** What a step does in its chain: keeps or drops posts (a filter), sends
 * them to a receiver or writes them to the server log (a delivery), or
 * neither. A link can ask a watch's page to add one of a role (`?add=filter`, `?add=delivery`). */
export const STEP_ROLE = { FILTER: "filter", DELIVERY: "delivery", OTHER: "other" } as const;
export type StepRole = (typeof STEP_ROLE)[keyof typeof STEP_ROLE];

/** A step's role as the contract names it (`ACTION_KIND_FACTS`), as this
 * app groups it: an extract step neither filters nor delivers. */
const ROLE_OF: Record<(typeof ACTION_KIND_FACTS)[WatchActionKind]["role"], StepRole> = {
  filter: STEP_ROLE.FILTER,
  delivery: STEP_ROLE.DELIVERY,
  extract: STEP_ROLE.OTHER,
};

type StepWords = { description: string; noun: string; one: string };

/** A built-in kind as the app lists it: its words, and its role and whether
 * it can Send a test, as the contract gives them. */
export type StepKind = StepWords & { role: StepRole; testable: boolean };

/** Each built-in kind's words, in the order the Add a step menu lists them. */
const STEP_WORDS: Record<WatchActionKind, StepWords> = {
  semantic_filter: { description: "Keep the posts that match what you describe", noun: "filter", one: "a filter" },
  extract: { description: "Pull named fields out of each post", noun: "extract step", one: "an extract step" },
  webhook: { description: "Send each post to a URL", noun: "webhook step", one: "a webhook step" },
  bower: { description: "Send each post to an OpenBower signal", noun: "OpenBower step", one: "an OpenBower step" },
  slack: { description: "Send each post to a Slack channel or person", noun: "Slack step", one: "a Slack step" },
  log: { description: "Write each post to the server log", noun: "log step", one: "a log step" },
};

/** Every built-in kind in the order the Add a step menu lists them: its
 * words, and its role and whether it sends to a receiver it can Send a test
 * to (`testable`: the log delivers, but to no receiver), both as the contract
 * gives them. Typed over the generated kind enum, so a kind added to the
 * contract fails the type check here until it has words. Which ones have a
 * form yet is the form registry's (`_components/step-forms`). */
function stepKind(kind: WatchActionKind): StepKind {
  const facts = ACTION_KIND_FACTS[kind];
  return { ...STEP_WORDS[kind], role: ROLE_OF[facts.role], testable: facts.testable };
}

// Typed per kind by `stepKind`: the cast only says every kind is a key, which
// building from `STEP_WORDS` (a Record over the kinds) makes true.
export const STEP_KINDS = Object.fromEntries(
  (Object.keys(STEP_WORDS) as WatchActionKind[]).map((kind) => [kind, stepKind(kind)]),
) as Record<WatchActionKind, StepKind>;

/** The kinds of one role, in the Add a step menu's order. */
export function kindsOf(role: StepRole): WatchActionKind[] {
  return (Object.keys(STEP_KINDS) as WatchActionKind[]).filter((kind) => STEP_KINDS[kind].role === role);
}

/** A role a link can ask a step for (`?add=filter`): the `ADD_ASK` values
 * other than any step, each a step role. */
export type AddableRole = Exclude<AddAsk, typeof ADD_ASK.STEP> & StepRole;

/** The words for a step of one role: `add`, its button on an empty list and
 * its chooser's title on the watch page; `line`, what it does, as the Add a
 * step menu says it of a kind (Activity's guide pictures a watch with them). */
export const ROLE_WORDS: Record<AddableRole, { add: string; line: string }> = {
  [STEP_ROLE.FILTER]: { add: "Add a filter", line: STEP_KINDS.semantic_filter.description },
  [STEP_ROLE.DELIVERY]: { add: "Add a delivery", line: "Send each post where you work" },
};

/** Whether a link's `?add=` names a role a step can be added for. */
export function isAddableRole(value: string | null): value is AddableRole {
  return value === ADD_ASK.FILTER || value === ADD_ASK.DELIVERY;
}

/** A refused step save's messages: those under a setting the form shows
 * (`config.<field>`), by field, and the first one no field shows (the
 * settings as a whole, a setting the form keeps but doesn't show, the step's
 * kind), for above the buttons, so a refusal is never silent. One nested in a
 * field folds to it (`config.engine.model` under `engine`); one in a row of a
 * list keeps its row's path (`config.fields[1].name` under `fields[1].name`),
 * so it lands on that row; one in an entry of a map (`maps`: the server names
 * the entry by its key, `config.fields.who.[key]`) keeps its whole path, so
 * the form finds the row saved as that key. */
export function stepFieldErrors(
  errors: Record<string, string>,
  shown: readonly string[],
  maps: readonly string[] = [],
): { fields: Record<string, string>; other: string | null } {
  const fields: Record<string, string> = {};
  let other: string | null = null;
  for (const [key, message] of Object.entries(errors)) {
    const setting = key.startsWith("config.") ? key.slice("config.".length) : null;
    const field =
      setting === null
        ? undefined
        : shown.find((name) => setting === name || setting.startsWith(`${name}.`) || setting.startsWith(`${name}[`));
    const kept = field !== undefined && setting !== null && (setting.startsWith(`${field}[`) || (maps.includes(field) && setting !== field));
    if (field && setting !== null) fields[kept ? setting : field] ??= message;
    else other ??= message;
  }
  return { fields, other };
}

/** Why a saved step can't be edited here: said in the drawer in place of its
 * fields, with no Save. `null` when it can be. A saved step whose settings
 * didn't come at all (the server couldn't read them, so it sends none) is
 * refused whole: drawn as a new step, a save would replace them. Otherwise
 * the settings its form can't show are named (`StepForm.unreadable`). */
export function editRefusal(
  saved: boolean,
  prior: StepConfig | undefined,
  unreadable: (prior: StepConfig) => string[],
): string | null {
  if (!saved) return null;
  if (prior === undefined) return "This step's settings can't be read here, so it can't be edited.";
  const settings = unreadable(prior);
  return settings.length ? unreadableNote(settings) : null;
}

/** The settings a form can't show, named. */
export function unreadableNote(settings: readonly string[]): string {
  const what = settings.length === 1 ? "a setting" : "settings";
  return `This step has ${what} the app can't show yet (${settings.join(", ")}), so it can't be edited here.`;
}

/** Where a new step goes: before step `n` (1-based) is rank `n - 1`; none
 * appends it. */
export function insertRank(before: number | null): number | undefined {
  return before === null ? undefined : before - 1;
}

/** What removing a step takes with it: its waiting posts, which won't be
 * processed (its finished runs stay), and the steps after it, which move up;
 * `waiting` is null when the counts couldn't be read. */
export function removeNote(waiting: number | null, { last }: { last: boolean }): string {
  const parts = [];
  if (waiting) parts.push(`Its ${formatCount(waiting)} waiting ${waiting === 1 ? "post" : "posts"} won't be processed.`);
  if (!last) parts.push("The steps after it move up.");
  return parts.length ? parts.join(" ") : "Posts stop going through it.";
}
