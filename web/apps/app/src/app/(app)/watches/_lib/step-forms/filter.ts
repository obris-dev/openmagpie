import type { SemanticFilterConfig } from "@magpie/schema";

import type { StepConfig, StepForm } from "./view";

/** A filter's settings as the contract defines them (every one given). */
export type FilterConfig = SemanticFilterConfig;

/** A filter's form: what it looks for, the score a post passes at, whether it
 * reads the page a post links to, and the model (empty for the server's). */
export type FilterValues = { instructions: string; threshold: string; readLinked: boolean; model: string };

export const FILTER_FIELD = {
  INSTRUCTIONS: "instructions",
  THRESHOLD: "threshold",
  READ_LINKED: "fetch_external_content",
  ENGINE: "engine",
} as const;

const DEFAULT_THRESHOLD = 0.8;

/** An engine and model as one Select value; "" is the server's default. */
export function engineValue(kind: string, model: string): string {
  return kind || model ? JSON.stringify([kind, model]) : "";
}

export function engineOf(value: string): { kind: string; model: string } {
  if (!value) return { kind: "", model: "" };
  const [kind, model] = JSON.parse(value) as [string, string];
  return { kind, model };
}

/** A threshold as the box shows it: two places at least ("0.80"), more when
 * the saved one has them ("0.825"), never rounded, so saving an edit that
 * doesn't touch it sends back exactly what was saved. */
function thresholdText(value: number): string {
  const exact = String(value);
  return (exact.split(".")[1]?.length ?? 0) > 2 ? exact : value.toFixed(2);
}

function threshold(text: string): number | null {
  const value = Number(text);
  return text.trim() && Number.isFinite(value) && value > 0 && value <= 1 ? value : null;
}

export const FILTER_FORM: StepForm<FilterValues, FilterConfig> = {
  fields: Object.values(FILTER_FIELD),
  fieldOf: {
    instructions: FILTER_FIELD.INSTRUCTIONS,
    threshold: FILTER_FIELD.THRESHOLD,
    readLinked: FILTER_FIELD.READ_LINKED,
    model: FILTER_FIELD.ENGINE,
  },
  empty: () => ({ instructions: "", threshold: DEFAULT_THRESHOLD.toFixed(2), readLinked: true, model: "" }),
  fromConfig: (config) => {
    const engine = (config.engine ?? {}) as { kind?: string; model?: string };
    return {
      instructions: typeof config.instructions === "string" ? config.instructions : "",
      threshold: thresholdText(typeof config.threshold === "number" ? config.threshold : DEFAULT_THRESHOLD),
      readLinked: config.fetch_external_content !== false,
      model: engineValue(engine.kind ?? "", engine.model ?? ""),
    };
  },
  toConfig: (values, prior: StepConfig = {}) => ({
    ...prior,
    [FILTER_FIELD.INSTRUCTIONS]: values.instructions.trim(),
    // Saved only once `check` passes, so the threshold reads.
    [FILTER_FIELD.THRESHOLD]: threshold(values.threshold) ?? DEFAULT_THRESHOLD,
    [FILTER_FIELD.READ_LINKED]: values.readLinked,
    [FILTER_FIELD.ENGINE]: engineOf(values.model),
  }),
  changed: (values) => (values.readLinked ? [] : ["Skips linked articles"]),
  check: (values) => ({
    required: values.instructions.trim() ? [] : [FILTER_FIELD.INSTRUCTIONS],
    problems: threshold(values.threshold) === null ? { [FILTER_FIELD.THRESHOLD]: "A number above 0, up to 1." } : {},
  }),
};
