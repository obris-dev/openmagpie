import { describe, expect, it } from "vitest";

import { STEP_EDITORS, stepEditor } from ".";

describe("a step's editor", () => {
  it("is the kind's own, and none for a kind outside the contract", () => {
    expect(stepEditor("semantic_filter")).toBe(STEP_EDITORS.semantic_filter);
    expect(stepEditor("log")).toBeNull();
    expect(stepEditor("acme_crm")).toBeNull();
    // Names every object has, which a key check (`in`) would take for a kind.
    expect(stepEditor("constructor")).toBeNull();
    expect(stepEditor("toString")).toBeNull();
  });
});
