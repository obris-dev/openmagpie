import type { EngineStatus } from "@magpie/schema";

import { engineOf, engineValue } from "./engine";

/** Where the server's engine list stands: loading, failed, or read, with the
 * account's default connection (`defaultConnectionId`, null when the account
 * has none) and the engine it speaks (`defaultKind`). */
export type EngineRead =
  | { status: "loading" }
  | { status: "error" }
  | { status: "ok"; engines: EngineStatus[]; defaultConnectionId: string | null; defaultKind: string };

/** Whether the server doesn't know yet if `engine`'s LLM is available: never
 * checked (no `checked_at`, so no reason either). An older server sends no
 * `checked_at` but always a reason when its LLM is down, so it isn't; nor is
 * an LLM known to be down while a check of it runs again. */
function awaitingCheck(engine: EngineStatus): boolean {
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
  if (!engine.available || !model) return true;
  const models = engine.available_models ?? [];
  return models.length > 0 && models.length < LLM_REPORT_MODELS_MAX && !llmServes(models, model);
}

/** Under Model when the server's engine list couldn't be read (with Retry). */
export const MODELS_UNREAD = "Couldn't load the models.";

/** The Model menu for a step's saved choice (`current`, an `engineValue`)
 * on the LLM connection it runs on (`connectionId`, null for the default):
 * its options and the value to show selected.
 *
 * - "Server default" first, naming that connection's model once known.
 * - That connection's models, when it's reachable. They're engine-less
 *   (`{kind: "", model}`), so picking one keeps following the connection the
 *   step runs on.
 * - A step saved naming that connection's engine explicitly shows as the
 *   engine-less option (`selected`), and keeps its saved shape unless another
 *   is picked.
 * - A saved choice the menu doesn't list is "(not available now)" only when
 *   that connection's check says so (`notAvailableNow`); while the list
 *   loads, if it failed, or when the connection a step names isn't listed,
 *   it shows as itself. */
export function modelOptions(
  read: EngineRead,
  current: string,
  connectionId: string | null,
): { options: { value: string; label: string }[]; selected: string } {
  const runsOn = read.status === "ok" ? engineRunOn(read, connectionId) : undefined;
  const onTheDefault = read.status === "ok" && connectionId === null;
  const runsOnKind = runsOn?.kind ?? (onTheDefault ? read.defaultKind : "");
  const saved = engineOf(current);
  const selected = saved.kind && saved.kind === runsOnKind ? engineValue("", saved.model) : current;

  const defaultModel = runsOn?.default_model;
  const options = [{ value: "", label: defaultModel ? `Server default (${defaultModel})` : "Server default" }];
  for (const model of runsOn?.available ? (runsOn.available_models ?? []) : []) {
    options.push({ value: engineValue("", model), label: model });
  }

  if (selected && !options.some((option) => option.value === selected)) {
    const shown = engineOf(selected);
    const name = shown.model || `${shown.kind} default model`;
    // No engine for the account's default: it has no LLM. One a step names and isn't listed: can't say.
    const notNow = runsOn !== undefined ? notAvailableNow(runsOn, shown.model) : onTheDefault;
    options.push({ value: selected, label: notNow ? `${name} (not available now)` : name });
  }
  return { options, selected };
}

/** The engine of the connection a step runs on: the one it names, else the
 * account's default (an older server names no connection, so its one engine
 * of the kind). */
function engineRunOn(
  read: Extract<EngineRead, { status: "ok" }>,
  connectionId: string | null,
): EngineStatus | undefined {
  if (connectionId !== null) return read.engines.find((engine) => engine.connection_id === connectionId);
  return read.engines.find(
    (engine) => engine.connection_id === read.defaultConnectionId && engine.kind === read.defaultKind,
  );
}
