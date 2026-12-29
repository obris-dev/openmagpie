import type { EngineStatus } from "@magpie/schema";
import { matchesWords, searchGroups } from "@magpie/ui";

import { choiceValue } from "./engine";

/** Where the server's list of LLM connections stands: loading, failed, or
 * read, with the account's default connection (null when it has none). */
export type EngineRead =
  | { status: "loading" }
  | { status: "error" }
  | { status: "ok"; engines: EngineStatus[]; defaultConnectionId: string | null };

/** A step's choice: the connection it names (null: the default) and its
 * model (empty: that connection's default model). */
export type ModelChoice = { connectionId: string | null; model: string };

/** Whether the server doesn't know yet if `engine`'s LLM is available: never
 * checked (no `checked_at`, so no reason either), nor while a check of an
 * LLM known to be down runs again. */
export function awaitingCheck(engine: EngineStatus): boolean {
  return !engine.available && engine.checked_at === null && engine.unreachable_reason === null;
}

/** How many models a connection's report keeps; a list this long may be cut
 * short, so it can't say a model isn't served (`LLM_REPORT_MODELS_MAX` in
 * the schema's `connection_reports`). */
const LLM_REPORT_MODELS_MAX = 500;

/** Whether `models` serves `model`: by name, or a name without a tag as its
 * `:latest` (the schema's `llm_serves`, which the server's save check uses). */
export function llmServes(models: readonly string[], model: string): boolean {
  return models.includes(model) || (!model.includes(":") && models.includes(`${model}:latest`));
}

/** Whether a saved `model` reads as "(not available now)" on `engine`: its
 * LLM is down, or its last check listed models and not this one. Never while
 * it waits on a first check, or when the list can't say (none listed, or
 * cut short), as the server's save check. */
function notAvailableNow(engine: EngineStatus, model: string): boolean {
  if (awaitingCheck(engine)) return false;
  if (!engine.available) return true;
  const models = engine.available_models ?? [];
  return Boolean(model) && models.length > 0 && models.length < LLM_REPORT_MODELS_MAX && !llmServes(models, model);
}

/** Under Model when the server's list couldn't be read (with Retry). */
export const MODELS_UNREAD = "Couldn't load the models.";

/** A connection's status as its heading in the menu says it. */
export const MODEL_GROUP_STATUS = { UNREACHABLE: "Can't reach", NOT_CHECKED: "Not checked yet" } as const;

/** One choice in the Model menu: its value (`choiceValue`), its words, the
 * connection it's listed under (`group`, with that connection's status and
 * whether it's a warning; none for Default and an older step's row, above
 * the groups), whether it can't be picked, and the button's words while it's
 * picked. */
export type ModelOption = {
  value: string;
  label: string;
  aside?: string;
  group?: string;
  status?: string;
  warning?: boolean;
  disabled?: boolean;
  shown: string;
};

function defaultModelLabel(engine: EngineStatus | undefined): string {
  return engine?.default_model ? `Its default model (${engine.default_model})` : "Its default model";
}

function withNotNow(label: string, notNow: boolean): string {
  return notNow ? `${label} (not available now)` : label;
}

/** The engine of the account's default connection. */
export function defaultEngine(read: EngineRead): EngineStatus | undefined {
  if (read.status !== "ok" || read.defaultConnectionId === null) return undefined;
  return read.engines.find((engine) => engine.connection_id === read.defaultConnectionId);
}

/** One connection's choices: its listed models (off while it can't be
 * reached), its default model alone when it listed none, and the step's
 * saved choice on it when the list doesn't hold it, under its name and its
 * status ("Can't reach", "Not checked yet"). */
function groupOf(engine: EngineStatus, saved: ModelChoice): ModelOption[] {
  const id = engine.connection_id ?? "";
  const waiting = awaitingCheck(engine);
  const down = !engine.available && !waiting;
  const head = {
    group: engine.name,
    status: down ? MODEL_GROUP_STATUS.UNREACHABLE : waiting ? MODEL_GROUP_STATUS.NOT_CHECKED : undefined,
    warning: down,
  };
  const models = engine.available_models ?? [];
  const option = (model: string, label: string, disabled: boolean): ModelOption => ({
    ...head,
    value: choiceValue(id, model),
    label,
    disabled,
    shown: `${label} (${engine.name})`,
  });
  const rows: ModelOption[] = [];
  const onThis = saved.connectionId === id;
  if (onThis && saved.model && !models.includes(saved.model)) {
    rows.push(option(saved.model, withNotNow(saved.model, notAvailableNow(engine, saved.model)), false));
  }
  if (!models.length || (onThis && !saved.model)) {
    rows.push(option("", defaultModelLabel(engine), down && !(onThis && !saved.model)));
  }
  for (const model of models) rows.push(option(model, model, down));
  return rows;
}

/** The Model menu for a step's saved choice, narrowed by `query`: its
 * options, the value picked, and what the button says.
 *
 * - "Default (<the default's model>)" first, the default connection's name
 *   beside it: no connection and no model, so it follows the default.
 * - A step saved with a model and no connection (from before a model named
 *   its connection) right after, as itself, so it saves unchanged.
 * - Then a group per connection, the default first (`groupOf`), searched as
 *   every grouped picker is (`searchGroups`: a connection's name keeps its
 *   whole group, else the models that match). A row above the groups
 *   stays while it matches too.
 * - A saved choice on a connection the list doesn't hold, or while the list
 *   loads or failed, shows as itself. */
export function modelOptions(
  read: EngineRead,
  saved: ModelChoice,
  query = "",
): { options: ModelOption[]; selected: string; shown: string } {
  const selected = choiceValue(saved.connectionId, saved.model);
  const home = defaultEngine(read);
  const defaultLabel = home?.default_model ? `Default (${home.default_model})` : "Default";
  const top: ModelOption[] = [{ value: "", label: defaultLabel, aside: home?.name || undefined, shown: defaultLabel }];
  if (saved.connectionId === null && saved.model) {
    const label = withNotNow(`${saved.model} (Default connection)`, home ? notAvailableNow(home, saved.model) : false);
    top.push({ value: selected, label, shown: label });
  }
  const grouped =
    read.status === "ok"
      ? [...read.engines]
          .sort(
            (a, b) =>
              Number(b.connection_id === read.defaultConnectionId) - Number(a.connection_id === read.defaultConnectionId),
          )
          .flatMap((engine) => groupOf(engine, saved))
      : [];
  const all = [...top, ...grouped];
  if (!all.some((option) => option.value === selected)) {
    const label = saved.model || "Its default model";
    top.push({ value: selected, label, shown: label });
    all.push(top.at(-1)!);
  }
  const shown = all.find((option) => option.value === selected)?.shown ?? "";
  const groups = [...new Set(grouped.map((option) => option.group!))].map((heading) => ({
    heading,
    items: grouped.filter((option) => option.group === heading),
  }));
  const searched = searchGroups(groups, query, (option) => option.label).flatMap((group) => group.items);
  // A search keeps a row above the groups only when it matches too, so Enter
  // picks the top match rather than Default.
  const kept = top.filter((option) => matchesWords(`${option.label} ${option.aside ?? ""}`, query));
  return { options: [...kept, ...searched], selected, shown };
}

/** What's wrong with the step's pick right now, for under the field with
 * Check again: its connection hasn't been checked, can't be reached, or
 * didn't list its model. Null when nothing is (or the list isn't read). */
export function pickedProblem(read: EngineRead, saved: ModelChoice): string | null {
  if (read.status !== "ok") return null;
  const runsOn = saved.connectionId ?? read.defaultConnectionId;
  const engine = read.engines.find((one) => one.connection_id === runsOn);
  if (!engine) return null;
  if (awaitingCheck(engine)) return MODEL_GROUP_STATUS.NOT_CHECKED;
  if (!engine.available) return `Can't reach ${engine.name}`;
  if (saved.model && notAvailableNow(engine, saved.model)) return `${engine.name} didn't list ${saved.model}`;
  return null;
}
