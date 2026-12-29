import { describe, expect, it } from "vitest";
import type { EngineStatus } from "@magpie/schema";

import { engineValue } from "./engine";
import { llmServes, modelOptions, type EngineRead } from "./model-options";

const engine = (kind: string, models: string[], defaultModel = "", connectionId: string | null = null): EngineStatus => ({
  kind,
  connection_id: connectionId,
  name: "",
  available: true,
  available_models: models,
  default_model: defaultModel,
  unreachable_reason: null,
  problem: null,
  field: null,
  checked_at: null,
  checking: false,
});
const one: EngineRead = {
  status: "ok",
  defaultConnectionId: null,
  defaultKind: "openai_compat",
  engines: [engine("openai_compat", ["gpt-4o-mini", "gpt-4.1"], "gpt-4.1")],
};

describe("the Model menu", () => {
  it("names the server's default model, and lists the default engine's models engine-less", () => {
    const { options } = modelOptions(one, "", null);
    expect(options).toEqual([
      { value: "", label: "Server default (gpt-4.1)" },
      { value: engineValue("", "gpt-4o-mini"), label: "gpt-4o-mini" },
      { value: engineValue("", "gpt-4.1"), label: "gpt-4.1" },
    ]);
  });

  it("matches a step that names no engine, or names the default one, by its model", () => {
    for (const saved of [engineValue("", "gpt-4o-mini"), engineValue("openai_compat", "gpt-4o-mini")]) {
      const { options, selected } = modelOptions(one, saved, null);
      expect(selected, saved).toBe(engineValue("", "gpt-4o-mini"));
      expect(options.some((option) => option.label.includes("not available")), saved).toBe(false);
    }
  });

  it("shows a saved model as itself while the default's LLM waits on its first check", () => {
    const read = (only: EngineStatus): EngineRead => ({ ...one, engines: [only] });
    const unchecked = { ...engine("openai_compat", ["m1"]), available: false, available_models: [], checked_at: null };
    for (const waiting of [unchecked, { ...unchecked, checking: true }]) {
      const { options } = modelOptions(read(waiting), engineValue("", "phi4"), null);
      // FAILS ("(not available now)") if an LLM not checked yet reads as one that's down.
      expect(options.at(-1)).toEqual({ value: engineValue("", "phi4"), label: "phi4" });
    }
    const reason = "Can't reach an LLM at http://ollama.example.com:11434/v1.";
    const down = { ...unchecked, checked_at: "2026-12-28T12:00:00Z", unreachable_reason: reason };
    const downs = {
      "known down": down,
      "known down, checked again now": { ...down, checking: true },
      // An older server: no checked_at, but a reason.
      "down on an older server": { ...unchecked, unreachable_reason: reason },
    };
    for (const [label, known] of Object.entries(downs)) {
      const { options } = modelOptions(read(known), engineValue("", "phi4"), null);
      // FAILS (plain "phi4") if a down LLM with a reason reads as not checked yet.
      expect(options.at(-1)?.label, label).toBe("phi4 (not available now)");
    }
  });

  it("lists only the default connection's models, the one a step runs on", () => {
    const two: EngineRead = {
      status: "ok",
      defaultConnectionId: "conn-laptop",
      defaultKind: "openai_compat",
      // Not first, so only the connection picks it.
      engines: [
        engine("openai_compat", ["gpt-4.1"], "gpt-4.1", "conn-openai"),
        engine("openai_compat", ["qwen3:8b"], "qwen3:8b", "conn-laptop"),
      ],
    };
    expect(modelOptions(two, "", null).options).toEqual([
      { value: "", label: "Server default (qwen3:8b)" },
      { value: engineValue("", "qwen3:8b"), label: "qwen3:8b" },
    ]);
  });

  it("reads the connection a pinned step names, not the default", () => {
    const two: EngineRead = {
      status: "ok",
      defaultConnectionId: "conn-laptop",
      defaultKind: "openai_compat",
      engines: [
        engine("openai_compat", ["qwen3:8b"], "qwen3:8b", "conn-laptop"),
        engine("openai_compat", ["gpt-4.1", "big"], "gpt-4.1", "conn-lab"),
      ],
    };
    // FAILS if the menu lists the default's models for a step on another connection.
    expect(modelOptions(two, engineValue("", "big"), "conn-lab")).toEqual({
      options: [
        { value: "", label: "Server default (gpt-4.1)" },
        { value: engineValue("", "gpt-4.1"), label: "gpt-4.1" },
        { value: engineValue("", "big"), label: "big" },
      ],
      selected: engineValue("", "big"),
    });
  });

  it("lists no models when the default connection can't be reached", () => {
    const down: EngineRead = { ...one, engines: [{ ...engine("openai_compat", [], "gpt-4.1"), available: false }] };
    expect(modelOptions(down, "", null).options).toEqual([{ value: "", label: "Server default (gpt-4.1)" }]);
  });

  it("says a saved model is gone only once the list has loaded", () => {
    const gone = engineValue("", "retired-model");
    expect(modelOptions(one, gone, null).options.at(-1)?.label).toBe("retired-model (not available now)");
    expect(modelOptions({ status: "loading" }, gone, null).options.at(-1)?.label).toBe("retired-model");
    const failed = modelOptions({ status: "error" }, gone, null);
    expect(failed.options.at(-1)?.label).toBe("retired-model");
  });

  it("matches a name without a tag to its :latest, as the server does", () => {
    const ollama: EngineRead = { ...one, engines: [engine("openai_compat", ["llama3:latest"], "llama3:latest")] };
    // FAILS ("(not available now)") if a saved `llama3` doesn't match a listed `llama3:latest`.
    expect(modelOptions(ollama, engineValue("", "llama3"), null).options.at(-1)?.label).toBe("llama3");
    expect(llmServes(["llama3:latest"], "llama3:8b")).toBe(false);
    expect(llmServes(["llama3"], "llama3:latest")).toBe(false);
  });

  it("can't say a model is gone from a list cut short", () => {
    const many = Array.from({ length: 500 }, (_, i) => `m${i}`);
    const full: EngineRead = { ...one, engines: [engine("openai_compat", many, "m0")] };
    // FAILS ("(not available now)") if a list at the cap reads as complete.
    expect(modelOptions(full, engineValue("", "other"), null).options.at(-1)?.label).toBe("other");
  });

  it("shows a pinned step's model as itself when its connection isn't listed or not checked yet", () => {
    const unchecked = {
      ...engine("openai_compat", [], "", "conn-lab"),
      available: false,
      checked_at: null,
    };
    const reads: Record<string, EngineRead> = {
      "not listed": one,
      "not checked yet": { ...one, engines: [...one.engines, unchecked] },
    };
    for (const [label, read] of Object.entries(reads)) {
      const { options } = modelOptions(read, engineValue("", "big"), "conn-lab");
      // FAILS ("(not available now)", or the default's models) if a pinned step falls back to the default.
      expect(options, label).toEqual([
        { value: "", label: "Server default" },
        { value: engineValue("", "big"), label: "big" },
      ]);
    }
  });
});
