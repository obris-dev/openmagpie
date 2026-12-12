import { describe, expect, it } from "vitest";
import type { EngineStatus } from "@magpie/schema";

import { engineValue } from "./filter";
import { modelOptions, type EngineRead } from "./model-options";

const engine = (kind: string, models: string[], defaultModel = ""): EngineStatus => ({
  kind,
  available: true,
  available_models: models,
  default_model: defaultModel,
  how_to_fix: null,
  unreachable_reason: null,
});
const one: EngineRead = { status: "ok", defaultKind: "openai_compat", engines: [engine("openai_compat", ["gpt-4o-mini", "gpt-4.1"], "gpt-4.1")] };

describe("the Model menu", () => {
  it("names the server's default model, and lists the default engine's models engine-less", () => {
    const { options } = modelOptions(one, "");
    expect(options).toEqual([
      { value: "", label: "Server default (gpt-4.1)" },
      { value: engineValue("", "gpt-4o-mini"), label: "gpt-4o-mini" },
      { value: engineValue("", "gpt-4.1"), label: "gpt-4.1" },
    ]);
  });

  it("matches a step that names no engine, or names the default one, by its model", () => {
    for (const saved of [engineValue("", "gpt-4o-mini"), engineValue("openai_compat", "gpt-4o-mini")]) {
      const { options, selected } = modelOptions(one, saved);
      expect(selected, saved).toBe(engineValue("", "gpt-4o-mini"));
      expect(options.some((option) => option.label.includes("not available")), saved).toBe(false);
    }
  });

  it("with several engines, an engine-less step means the default engine's model", () => {
    const two: EngineRead = {
      status: "ok",
      defaultKind: "openai_compat",
      engines: [engine("openai_compat", ["llama3"]), engine("ollama", ["llama3"])],
    };
    const { options, selected } = modelOptions(two, engineValue("", "llama3"));
    expect(options.find((option) => option.value === selected)?.label).toBe("llama3 (openai_compat)");
    expect(options.map((option) => option.value)).toContain(engineValue("ollama", "llama3"));
  });

  it("says a saved model is gone only once the list has loaded", () => {
    const gone = engineValue("", "retired-model");
    expect(modelOptions(one, gone).options.at(-1)?.label).toBe("retired-model (not available now)");
    expect(modelOptions({ status: "loading" }, gone).options.at(-1)?.label).toBe("retired-model");
    const failed = modelOptions({ status: "error" }, gone);
    expect(failed.options.at(-1)?.label).toBe("retired-model");
    expect(failed.note).toBe("Couldn't load the models.");
  });
});
