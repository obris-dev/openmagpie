import { describe, expect, it } from "vitest";
import { WatchInputSchema } from "@magpie/schema";

import { FILTER_FORM, PATH_MAX_ACTIONS, engineOf, engineValue, insertRank, removeNote, stepFieldErrors } from ".";

describe("the filter's form", () => {
  it("starts at the defaults and needs what it looks for", () => {
    const empty = FILTER_FORM.empty();
    expect(empty).toEqual({ instructions: "", threshold: "0.80", readLinked: true, model: "" });
    expect(FILTER_FORM.check(empty)).toEqual({ required: ["instructions"], problems: {} });
  });

  it("refuses a pass score outside 0 to 1", () => {
    for (const threshold of ["0", "1.5", "", "abc", "-0.2"]) {
      const values = { ...FILTER_FORM.empty(), instructions: "hiring", threshold };
      expect(FILTER_FORM.check(values).problems, threshold).toEqual({ threshold: "A number above 0, up to 1." });
    }
    expect(FILTER_FORM.check({ ...FILTER_FORM.empty(), instructions: "hiring", threshold: "1" })).toEqual({
      required: [],
      problems: {},
    });
  });

  it("reads a saved step and saves it back, keeping settings it doesn't show", () => {
    const saved = {
      instructions: "A team hiring a data engineer",
      threshold: 0.75,
      fetch_external_content: false,
      engine: { kind: "openai", model: "gpt-5.4-mini" },
      set_by_the_cli: 3,
    };
    const values = FILTER_FORM.fromConfig(saved);
    expect(values).toEqual({
      instructions: "A team hiring a data engineer",
      threshold: "0.75",
      readLinked: false,
      model: engineValue("openai", "gpt-5.4-mini"),
    });
    expect(FILTER_FORM.toConfig(values, saved)).toEqual(saved);
  });

  it("names what's off its default under Advanced, and keeps a step that skips linked articles skipping", () => {
    expect(FILTER_FORM.changed(FILTER_FORM.empty())).toEqual([]);
    const skipping = FILTER_FORM.fromConfig({ instructions: "hiring", threshold: 0.8, fetch_external_content: false });
    expect(FILTER_FORM.changed(skipping)).toEqual(["Skips linked articles"]);
    expect(FILTER_FORM.toConfig(skipping).fetch_external_content).toBe(false);
    // The model is a main field, not under Advanced.
    const pinned = { ...FILTER_FORM.empty(), model: engineValue("openai", "gpt-4.1-mini") };
    expect(FILTER_FORM.changed(pinned)).toEqual([]);
  });

  it("writes the server's default model as an empty engine", () => {
    const values = { ...FILTER_FORM.empty(), instructions: "  hiring  " };
    expect(FILTER_FORM.toConfig(values)).toEqual({
      instructions: "hiring",
      threshold: 0.8,
      fetch_external_content: true,
      engine: { kind: "", model: "" },
    });
    expect(engineOf(engineValue("ollama", "llama3:8b"))).toEqual({ kind: "ollama", model: "llama3:8b" });
  });
});

describe("adding a step", () => {
  it("goes before the step it was asked at, or at the end", () => {
    expect(insertRank(1)).toBe(0);
    expect(insertRank(3)).toBe(2);
    expect(insertRank(null)).toBeUndefined();
  });

  it("holds the server's step cap", () => {
    const steps = (n: number) =>
      Array.from({ length: n }, () => ({ kind: "log" as const, config: {} }));
    expect(WatchInputSchema.safeParse({ name: "w", actions: steps(PATH_MAX_ACTIONS) }).success).toBe(true);
    expect(WatchInputSchema.safeParse({ name: "w", actions: steps(PATH_MAX_ACTIONS + 1) }).success).toBe(false);
  });
});

describe("a refused save", () => {
  it("puts each setting's message under it, and the rest above the buttons", () => {
    expect(
      stepFieldErrors({ "config.threshold": "too high", config: "the settings don't fit", kind: "unknown kind" }),
    ).toEqual({ fields: { threshold: "too high" }, other: "the settings don't fit" });
    expect(stepFieldErrors({})).toEqual({ fields: {}, other: null });
  });
});

describe("removing a step", () => {
  it("says what goes with it", () => {
    expect(removeNote(4, { last: false })).toBe("Its 4 waiting posts won't be processed. The steps after it move up.");
    expect(removeNote(1, { last: true })).toBe("Its 1 waiting post won't be processed.");
    expect(removeNote(0, { last: false })).toBe("The steps after it move up.");
    expect(removeNote(null, { last: true })).toBe("Posts stop going through it.");
  });
});
