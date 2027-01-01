import { describe, expect, it } from "vitest";
import type { EngineStatus } from "@magpie/schema";

import { CONNECTION_STATUS } from "@/app/_lib/connection-status";
import { choiceOf, choiceValue } from "./engine";
import {
  llmServes,
  modelOptions,
  pickedProblem,
  type EngineRead,
  type ModelChoice,
} from "./model-options";

const engine = (connectionId: string, name: string, models: string[], defaultModel = ""): EngineStatus => ({
  kind: "openai_compat",
  connection_id: connectionId,
  name,
  available: true,
  available_models: models,
  default_model: defaultModel,
  unreachable_reason: null,
  problem: null,
  field: null,
  checked_at: "2026-12-28T12:00:00Z",
  checking: false,
  service_name: null,
});
const home = engine("c-home", "Home Ollama", ["qwen3.5:9b", "llama3.2:3b"], "qwen3.5:9b");
const openai = engine("c-openai", "OpenAI", ["gpt-5.4-mini"], "gpt-5.4-mini");
// The default isn't first, so only the default's id puts it first.
const two: EngineRead = { status: "ok", defaultConnectionId: "c-home", engines: [openai, home] };
const DEFAULT: ModelChoice = { connectionId: null, model: "" };
const inGroup = (read: EngineRead, saved: ModelChoice, id: string) =>
  modelOptions(read, saved).options.filter((option) => option.value && choiceOf(option.value).connectionId === id);
const down = { ...openai, available: false, unreachable_reason: "Can't reach an LLM at https://api.example.com/v1." };
const unchecked = { ...openai, available: false, available_models: [], checked_at: null };

describe("the Model menu", () => {
  it("offers Default, then each connection's models under its name, the default first", () => {
    const { options, selected, shown } = modelOptions(two, DEFAULT);
    expect([selected, shown]).toEqual(["", "Default (qwen3.5:9b)"]);
    expect(options.map((option) => [option.group ?? null, option.label])).toEqual([
      [null, "Default (qwen3.5:9b)"],
      ["Home Ollama", "qwen3.5:9b"],
      ["Home Ollama", "llama3.2:3b"],
      ["OpenAI", "gpt-5.4-mini"],
    ]);
    expect(options[0]?.aside).toBe("Home Ollama");
  });

  it("saves a picked model with its connection, and Default with neither", () => {
    // FAILS if a pick loses the connection it was listed under.
    expect(choiceOf(choiceValue("c-openai", "gpt-5.4-mini"))).toEqual({ connectionId: "c-openai", model: "gpt-5.4-mini" });
    expect(choiceOf("")).toEqual(DEFAULT);
    expect(choiceValue(null, "")).toBe("");
  });

  it("names a pick with its connection on the button, and lists it once", () => {
    const { options, selected, shown } = modelOptions(two, { connectionId: "c-openai", model: "gpt-5.4-mini" });
    expect(shown).toBe("gpt-5.4-mini (OpenAI)");
    expect(options.filter((option) => option.value === selected)).toHaveLength(1);
  });

  it("searches as every grouped picker does", () => {
    const labels = (query: string) => modelOptions(two, DEFAULT, query).options.map((option) => option.label);
    // A model's words keep only the models that match. FAILS (Default first,
    // what Enter picks) if Default stays when it doesn't match.
    expect(labels("3.2")).toEqual(["llama3.2:3b"]);
    // A connection's name keeps its whole group; Default stays while its
    // words or its connection's match.
    expect(labels("home")).toEqual(["Default (qwen3.5:9b)", "qwen3.5:9b", "llama3.2:3b"]);
    expect(labels("default")).toEqual(["Default (qwen3.5:9b)"]);
    expect(labels("nothing like it")).toEqual([]);
  });

  it("offers a connection's default model alone when it listed none", () => {
    const quiet = { ...openai, available_models: [] };
    expect(inGroup({ ...two, engines: [home, quiet] }, DEFAULT, "c-openai")).toMatchObject([
      { value: choiceValue("c-openai", ""), label: "Its default model (gpt-5.4-mini)", group: "OpenAI" },
    ]);
  });

  it("marks a connection it can't reach, and turns its models off", () => {
    const group = inGroup({ ...two, engines: [home, down] }, DEFAULT, "c-openai");
    expect(group[0]).toMatchObject({ status: CONNECTION_STATUS.UNREACHABLE, warning: true });
    // FAILS if a step can be moved onto an LLM it can't reach.
    expect(group.length > 0 && group.every((option) => option.disabled)).toBe(true);
  });

  it("keeps a connection that answered with a problem pickable", () => {
    // Reachable, but its settings need a fix: its models still list.
    const problem = { ...openai, problem: "The key was refused.", field: "api_key" };
    expect(inGroup({ ...two, engines: [home, problem] }, DEFAULT, "c-openai")).toMatchObject([
      { value: choiceValue("c-openai", "gpt-5.4-mini"), disabled: false },
    ]);
  });

  it("says a connection hasn't been checked yet, and doesn't call its saved model gone", () => {
    const [saved] = inGroup({ ...two, engines: [home, unchecked] }, { connectionId: "c-openai", model: "phi4" }, "c-openai");
    expect(saved?.status).toBe(CONNECTION_STATUS.NOT_CHECKED);
    // FAILS ("(not available now)") if an LLM not checked yet reads as one that's down.
    expect(saved?.label).toBe("phi4");
  });

  it("keeps a saved model the last check didn't list, marked", () => {
    const { options, shown } = modelOptions(two, { connectionId: "c-home", model: "retired" });
    expect(options.find((option) => option.value === choiceValue("c-home", "retired"))?.label).toBe("retired (not available now)");
    expect(shown).toBe("retired (not available now) (Home Ollama)");
  });

  it("keeps a step saved with a model and no connection as it is, after Default", () => {
    const { options, selected } = modelOptions(two, { connectionId: null, model: "llama3.2:3b" });
    // FAILS if an older step reads as Default or as a pick on a connection, so a save would change it.
    expect(selected).toBe(choiceValue(null, "llama3.2:3b"));
    expect(options[1]).toMatchObject({ value: selected, label: "llama3.2:3b (Default connection)" });
    expect(options[1]?.group).toBeUndefined();
    expect(modelOptions(two, { connectionId: null, model: "gone" }).options[1]?.label).toBe(
      "gone (Default connection) (not available now)",
    );
  });

  it("shows a saved choice as itself while the list loads, failed, or doesn't hold its connection", () => {
    const pinned = { connectionId: "c-lab", model: "big" };
    for (const read of [{ status: "loading" } as const, { status: "error" } as const, two]) {
      const { options, selected, shown } = modelOptions(read, pinned);
      expect(options.find((option) => option.value === selected)?.label, read.status).toBe("big");
      expect(shown).toBe("big");
    }
  });

  it("matches a name without a tag to its :latest, as the server does", () => {
    const ollama = { ...home, available_models: ["llama3:latest"] };
    const [saved] = inGroup({ ...two, engines: [ollama] }, { connectionId: "c-home", model: "llama3" }, "c-home");
    // FAILS ("(not available now)") if a saved `llama3` doesn't match a listed `llama3:latest`.
    expect(saved?.label).toBe("llama3");
    expect(llmServes(["llama3:latest"], "llama3:8b")).toBe(false);
    expect(llmServes(["llama3"], "llama3:latest")).toBe(false);
  });

  it("can't say a model is gone from a list cut short", () => {
    const full = { ...home, available_models: Array.from({ length: 500 }, (_, i) => `m${i}`) };
    const [saved] = inGroup({ ...two, engines: [full] }, { connectionId: "c-home", model: "other" }, "c-home");
    // FAILS ("(not available now)") if a list at the cap reads as complete.
    expect(saved?.label).toBe("other");
  });

  it("offers just Default when the account has no connections", () => {
    expect(modelOptions({ status: "ok", defaultConnectionId: null, engines: [] }, DEFAULT).options).toEqual([
      { value: "", label: "Default", aside: undefined, shown: "Default" },
    ]);
  });
});

describe("what's wrong with the pick, for Check again", () => {
  it("names a connection not checked yet, one it can't reach, and a model it didn't list", () => {
    expect(pickedProblem({ ...two, engines: [home, unchecked] }, { connectionId: "c-openai", model: "" })).toBe(
      CONNECTION_STATUS.NOT_CHECKED,
    );
    expect(pickedProblem({ ...two, engines: [home, down] }, { connectionId: "c-openai", model: "" })).toBe("Can't reach OpenAI");
    // Default follows the default connection.
    expect(pickedProblem(two, { connectionId: null, model: "gone" })).toBe("Home Ollama didn't list gone");
  });

  it("says nothing when the pick is fine or the list isn't read", () => {
    // FAILS if Check again shows on every step.
    expect(pickedProblem(two, DEFAULT)).toBeNull();
    expect(pickedProblem(two, { connectionId: "c-openai", model: "gpt-5.4-mini" })).toBeNull();
    expect(pickedProblem({ status: "loading" }, DEFAULT)).toBeNull();
  });
});
