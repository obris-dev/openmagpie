import { describe, expect, it } from "vitest";
import { WatchInputSchema } from "@magpie/schema";

import { FILTER_FIELD, FILTER_FORM, PATH_MAX_ACTIONS, STEP_KINDS, editedFields, insertRank, removeNote, stepFieldErrors } from ".";

describe("the filter's form", () => {
  it("starts at the defaults and needs what it looks for", () => {
    const empty = FILTER_FORM.empty();
    expect(empty).toEqual({ instructions: "", threshold: "0.80", readLinked: true, model: "", connectionId: null });
    expect(FILTER_FORM.check(empty)).toEqual({ required: ["instructions"], problems: {} });
  });

  it("opens a saved threshold exactly, so saving sends it back unchanged", () => {
    for (const saved of [0.8, 0.75, 0.825, 0.001, 1]) {
      const values = FILTER_FORM.fromConfig({ instructions: "x", threshold: saved });
      expect(FILTER_FORM.check(values).problems, String(saved)).toEqual({});
      expect(FILTER_FORM.toConfig(values).threshold, String(saved)).toBe(saved);
    }
    expect(FILTER_FORM.fromConfig({ instructions: "x", threshold: 0.8 }).threshold).toBe("0.80");
    expect(FILTER_FORM.fromConfig({ instructions: "x", threshold: 0.825 }).threshold).toBe("0.825");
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
      engine: { kind: "", model: "gpt-5.4-mini" },
      connection_id: "c1",
      set_by_the_cli: 3,
    };
    const values = FILTER_FORM.fromConfig(saved);
    expect(values).toEqual({
      instructions: "A team hiring a data engineer",
      threshold: "0.75",
      readLinked: false,
      model: "gpt-5.4-mini",
      connectionId: "c1",
    });
    expect(FILTER_FORM.toConfig(values, saved)).toEqual(saved);
  });

  it("names what's off its default under Advanced, and keeps a step that skips linked articles skipping", () => {
    expect(FILTER_FORM.changed(FILTER_FORM.empty())).toEqual([]);
    const skipping = FILTER_FORM.fromConfig({ instructions: "hiring", threshold: 0.8, fetch_external_content: false });
    expect(FILTER_FORM.changed(skipping)).toEqual(["Skips linked articles"]);
    expect(FILTER_FORM.toConfig(skipping).fetch_external_content).toBe(false);
    // The model is a main field, not under Advanced.
    const pinned = { ...FILTER_FORM.empty(), model: "gpt-4.1-mini", connectionId: "c1" };
    expect(FILTER_FORM.changed(pinned)).toEqual([]);
  });

  it("writes Default as no connection and no model", () => {
    const values = { ...FILTER_FORM.empty(), instructions: "  hiring  " };
    expect(FILTER_FORM.toConfig(values)).toEqual({
      instructions: "hiring",
      threshold: 0.8,
      fetch_external_content: true,
      engine: { kind: "", model: "" },
      connection_id: null,
    });
    // A picked model saves its connection with it; an older step's kind isn't sent back.
    const picked = { ...values, model: "llama3:8b", connectionId: "c-lab" };
    const older = { engine: { kind: "openai_compat", model: "m" }, connection_id: null };
    expect(FILTER_FORM.toConfig(picked, older)).toMatchObject({
      engine: { kind: "", model: "llama3:8b" },
      connection_id: "c-lab",
    });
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
  const shown = FILTER_FORM.fields;

  it("puts each shown setting's message under it, and the rest above the buttons", () => {
    expect(
      stepFieldErrors({ "config.threshold": "too high", config: "the settings don't fit", kind: "unknown kind" }, shown),
    ).toEqual({ fields: { threshold: "too high" }, other: "the settings don't fit" });
    expect(stepFieldErrors({}, shown)).toEqual({ fields: {}, other: null });
  });

  it("puts a nested setting's message under the field above it", () => {
    expect(stepFieldErrors({ "config.engine.model": "pick its connection" }, shown)).toEqual({
      fields: { engine: "pick its connection" },
      other: null,
    });
  });

  it("never leaves a refusal no field shows unsaid", () => {
    expect(stepFieldErrors({ "config.__root__": "the settings don't fit" }, shown)).toEqual({
      fields: {},
      other: "the settings don't fit",
    });
    expect(stepFieldErrors({ "config.set_by_the_cli": "no longer allowed" }, shown).other).toBe("no longer allowed");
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

describe("an edit clears the server's message under its field", () => {
  it("names the field each changed value shows under", () => {
    const before = FILTER_FORM.empty();
    expect(editedFields(FILTER_FORM, before, before)).toEqual([]);
    expect(editedFields(FILTER_FORM, before, { ...before, threshold: "0.9", model: "m" })).toEqual([
      FILTER_FIELD.THRESHOLD,
      FILTER_FIELD.ENGINE,
    ]);
  });

  it("maps every value to a field the form shows", () => {
    expect(Object.values(FILTER_FORM.fieldOf).every((field) => FILTER_FORM.fields.includes(field))).toBe(true);
  });
});

describe("each kind's name", () => {
  it("carries its article, never 'a extract step'", () => {
    for (const { noun, one } of Object.values(STEP_KINDS)) expect(one).toMatch(new RegExp(`^an? ${noun}$`));
    expect(STEP_KINDS.extract.one).toBe("an extract step");
  });
});
