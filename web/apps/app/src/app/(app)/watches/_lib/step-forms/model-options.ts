import type { EngineStatus } from "@magpie/schema";

import { engineOf, engineValue } from "./engine";

/** Where the server's engine list stands: loading, failed, or read, with the
 * connection a step runs on (`defaultConnectionId`, null when the account has
 * none) and the engine it speaks (`defaultKind`). */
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

/** Under Model when the server's engine list couldn't be read (with Retry). */
export const MODELS_UNREAD = "Couldn't load the models.";

/** The Model menu for a step's saved choice (`current`, an `engineValue`):
 * its options and the value to show selected.
 *
 * - "Server default" first, naming the default connection's model once known.
 * - The default connection's models, when it's reachable, the one a step
 *   runs on. They're engine-less (`{kind: "", model}`), so picking one keeps
 *   following whatever the account makes the default.
 * - A step saved naming the default engine explicitly shows as the engine-less
 *   option (`selected`), and keeps its saved shape unless another is picked.
 * - A saved choice the server doesn't list is "(not available now)" only once
 *   the list has loaded and the default's LLM has been checked; while it
 *   loads, while the LLM waits on a check, or if the list failed, it shows as
 *   itself. */
export function modelOptions(
  read: EngineRead,
  current: string,
): { options: { value: string; label: string }[]; selected: string } {
  const defaultKind = read.status === "ok" ? read.defaultKind : "";
  const saved = engineOf(current);
  const selected = saved.kind && saved.kind === defaultKind ? engineValue("", saved.model) : current;

  const runsOn = read.status === "ok" ? defaultEngine(read) : undefined;
  const defaultModel = runsOn?.default_model;
  const options = [{ value: "", label: defaultModel ? `Server default (${defaultModel})` : "Server default" }];
  for (const model of runsOn?.available ? (runsOn.available_models ?? []) : []) {
    options.push({ value: engineValue("", model), label: model });
  }

  if (selected && !options.some((option) => option.value === selected)) {
    const shown = engineOf(selected);
    const name = shown.model || `${shown.kind} default model`;
    const known = read.status === "ok" && !(runsOn !== undefined && awaitingCheck(runsOn));
    options.push({ value: selected, label: known ? `${name} (not available now)` : name });
  }
  return { options, selected };
}

/** The engine of the connection a step runs on: the account's default
 * (an older server names no connection, so its one engine of the kind). */
function defaultEngine(read: Extract<EngineRead, { status: "ok" }>): EngineStatus | undefined {
  return read.engines.find(
    (engine) => engine.connection_id === read.defaultConnectionId && engine.kind === read.defaultKind,
  );
}
