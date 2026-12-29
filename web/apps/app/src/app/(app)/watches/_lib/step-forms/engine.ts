import type { StepConfig } from "./view";

/** What the steps that ask a model share (Filter, Extract): the model they
 * run on and whether they read the page a post links to. */

/** An engine and model as one Select value; "" is the server's default. */
export function engineValue(kind: string, model: string): string {
  return kind || model ? JSON.stringify([kind, model]) : "";
}

export function engineOf(value: string): { kind: string; model: string } {
  if (!value) return { kind: "", model: "" };
  const [kind, model] = JSON.parse(value) as [string, string];
  return { kind, model };
}

/** A saved step's model, as an `engineValue`. */
export function savedModel(config: StepConfig): string {
  const engine = (config.engine ?? {}) as { kind?: string; model?: string };
  return engineValue(engine.kind ?? "", engine.model ?? "");
}

/** Where a step's LLM connection sits in its config. */
export const CONNECTION_FIELD = "connection_id";

/** The LLM connection a saved step runs on, kept through a save and read by
 * its Model picker (the form doesn't pick one yet); null is the account's
 * default. */
export function savedConnection(config: StepConfig): string | null {
  return typeof config.connection_id === "string" ? config.connection_id : null;
}

/** Whether a saved step reads linked articles: on unless turned off. */
export function savedReadLinked(config: StepConfig): boolean {
  return config.fetch_external_content !== false;
}

/** What its Advanced heading names when reading linked articles is off. */
export function readLinkedChanged(readLinked: boolean): string[] {
  return readLinked ? [] : ["Skips linked articles"];
}
