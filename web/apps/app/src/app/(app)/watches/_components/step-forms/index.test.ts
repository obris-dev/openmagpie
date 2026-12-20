import { describe, expect, it } from "vitest";

import { STEP_EDITORS, editableKind } from ".";

describe("a step's kind, when it can be edited", () => {
  it("is the kind with a form, and null for the rest", () => {
    expect(editableKind("semantic_filter")).toBe("semantic_filter");
    expect(editableKind("extract")).toBe("extract");
    expect(editableKind("log")).toBe("log");
    expect(editableKind("webhook")).toBe("webhook");
    expect(editableKind("bower")).toBe("bower");
    expect(editableKind("acme_crm")).toBeNull();
    // Names every object has, which a key check (`in`) would take for a kind.
    expect(editableKind("constructor")).toBeNull();
    expect(editableKind("toString")).toBeNull();
  });
});

describe("which steps have Send a test", () => {
  it("is the ones that send somewhere: a webhook and an OpenBower step", () => {
    const sending = Object.entries(STEP_EDITORS)
      .filter(([, editor]) => editor?.sendsTest)
      .map(([kind]) => kind);
    expect(sending).toEqual(["webhook", "bower"]);
  });
});
