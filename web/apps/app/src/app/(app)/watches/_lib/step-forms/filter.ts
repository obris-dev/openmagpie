import type { SemanticFilterConfig } from "@magpie/schema";

import { CONNECTION_FIELD, engineOf, readLinkedChanged, savedConnection, savedModel, savedReadLinked } from "./engine";
import type { StepConfig, StepForm } from "./view";

/** A filter's settings as the contract defines them (every one given). */
export type FilterConfig = SemanticFilterConfig;

/** A filter's form: what it looks for, the score a post passes at, whether it
 * reads the page a post links to, and the model (empty for the server's) on
 * the LLM connection it runs on (null: the default), which the form keeps. */
export type FilterValues = {
  instructions: string;
  threshold: string;
  readLinked: boolean;
  model: string;
  connectionId: string | null;
};

export const FILTER_FIELD = {
  INSTRUCTIONS: "instructions",
  THRESHOLD: "threshold",
  READ_LINKED: "fetch_external_content",
  ENGINE: "engine",
} as const;

const DEFAULT_THRESHOLD = 0.8;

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
    connectionId: FILTER_FIELD.ENGINE, // carried, never edited here: a refusal of it sits with Model
  },
  empty: () => ({
    instructions: "",
    threshold: DEFAULT_THRESHOLD.toFixed(2),
    readLinked: true,
    model: "",
    connectionId: null,
  }),
  fromConfig: (config) => ({
    instructions: typeof config.instructions === "string" ? config.instructions : "",
    threshold: thresholdText(typeof config.threshold === "number" ? config.threshold : DEFAULT_THRESHOLD),
    readLinked: savedReadLinked(config),
    model: savedModel(config),
    connectionId: savedConnection(config),
  }),
  toConfig: (values, prior: StepConfig = {}) => ({
    ...prior,
    [FILTER_FIELD.INSTRUCTIONS]: values.instructions.trim(),
    // Saved only once `check` passes, so the threshold reads.
    [FILTER_FIELD.THRESHOLD]: threshold(values.threshold) ?? DEFAULT_THRESHOLD,
    [FILTER_FIELD.READ_LINKED]: values.readLinked,
    [FILTER_FIELD.ENGINE]: engineOf(values.model),
    [CONNECTION_FIELD]: values.connectionId,
  }),
  changed: (values) => readLinkedChanged(values.readLinked),
  check: (values) => ({
    required: values.instructions.trim() ? [] : [FILTER_FIELD.INSTRUCTIONS],
    problems: threshold(values.threshold) === null ? { [FILTER_FIELD.THRESHOLD]: "A number above 0, up to 1." } : {},
  }),
};
