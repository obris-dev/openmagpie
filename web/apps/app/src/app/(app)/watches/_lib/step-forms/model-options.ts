import type { EngineStatus } from "@magpie/schema";

import { engineOf, engineValue } from "./filter";

/** Where the server's engine list stands: loading, failed, or read, with the
 * engine a step that names none resolves to (`defaultKind`). */
export type EngineRead =
  | { status: "loading" }
  | { status: "error" }
  | { status: "ok"; engines: EngineStatus[]; defaultKind: string };

/** The Model menu for a step's saved choice (`current`, an `engineValue`):
 * its options, the value to show selected, and a note under the field.
 *
 * - "Server default" first, naming the default engine's model once known.
 * - Each reachable engine's models. The default engine's are engine-less
 *   (`{kind: "", model}`), so picking one keeps following whatever engine the
 *   server makes the default; another engine's name it.
 * - A step saved naming the default engine explicitly shows as the engine-less
 *   option (`selected`), and keeps its saved shape unless another is picked.
 * - A saved choice the server doesn't list is "(not available now)" only once
 *   the list has loaded; while it loads, or if it failed, it shows as itself. */
export function modelOptions(
  read: EngineRead,
  current: string,
): { options: { value: string; label: string }[]; selected: string; note: string | null } {
  const defaultKind = read.status === "ok" ? read.defaultKind : "";
  const saved = engineOf(current);
  const selected = saved.kind && saved.kind === defaultKind ? engineValue("", saved.model) : current;

  const engines = read.status === "ok" ? read.engines : [];
  const several = engines.length > 1;
  const defaultModel = engines.find((engine) => engine.kind === defaultKind)?.default_model;
  const options = [{ value: "", label: defaultModel ? `Server default (${defaultModel})` : "Server default" }];
  for (const engine of engines.filter((item) => item.available)) {
    const isDefault = engine.kind === defaultKind;
    for (const model of engine.available_models ?? []) {
      options.push({
        value: engineValue(isDefault ? "" : engine.kind, model),
        label: several ? `${model} (${engine.kind})` : model,
      });
    }
  }

  if (selected && !options.some((option) => option.value === selected)) {
    const shown = engineOf(selected);
    const name = shown.model || `${shown.kind} default model`;
    options.push({ value: selected, label: read.status === "ok" ? `${name} (not available now)` : name });
  }
  return { options, selected, note: read.status === "error" ? "Couldn't load the models." : null };
}
