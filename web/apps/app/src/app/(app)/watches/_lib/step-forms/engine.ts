import type { StepConfig } from "./view";

/** What the steps that ask a model share (Filter, Extract): the LLM
 * connection and model they run on, and whether they read the page a post
 * links to. */

/** A connection and model as one Select value; "" is Default (the
 * account's default connection, its default model). */
export function choiceValue(connectionId: string | null, model: string): string {
  return connectionId !== null || model ? JSON.stringify([connectionId, model]) : "";
}

export function choiceOf(value: string): { connectionId: string | null; model: string } {
  if (!value) return { connectionId: null, model: "" };
  const [connectionId, model] = JSON.parse(value) as [string | null, string];
  return { connectionId, model };
}

/** A saved step's model ("" for its connection's default model). Its
 * `engine.kind` is never read. */
export function savedModel(config: StepConfig): string {
  const engine = (config.engine ?? {}) as { model?: string };
  return engine.model ?? "";
}

/** Where a step's LLM connection sits in its config. */
export const CONNECTION_FIELD = "connection_id";

/** The LLM connection a saved step runs on; null is the account's default. */
export function savedConnection(config: StepConfig): string | null {
  return typeof config.connection_id === "string" ? config.connection_id : null;
}

/** The model and connection a step saves: a model belongs to its
 * connection, and Default saves neither. `kind` is unused, sent empty. */
export function engineConfig(values: { model: string; connectionId: string | null }) {
  return { engine: { kind: "", model: values.model.trim() }, [CONNECTION_FIELD]: values.connectionId };
}

/** Whether a saved step reads linked articles: on unless turned off. */
export function savedReadLinked(config: StepConfig): boolean {
  return config.fetch_external_content !== false;
}

/** What its Advanced heading names when reading linked articles is off. */
export function readLinkedChanged(readLinked: boolean): string[] {
  return readLinked ? [] : ["Skips linked articles"];
}
