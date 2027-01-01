import { describe, expect, it } from "vitest";

import { STEP_KINDS, STEP_ROLE, kindsOf } from "../../_lib/step-forms";
import { editableKind } from ".";

describe("a step's kind, when it can be edited", () => {
  it("is the kind with a form, and null for the rest", () => {
    expect(editableKind("semantic_filter")).toBe("semantic_filter");
    expect(editableKind("extract")).toBe("extract");
    expect(editableKind("log")).toBe("log");
    expect(editableKind("webhook")).toBe("webhook");
    expect(editableKind("bower")).toBe("bower");
    // Its form comes next: until then a Slack step has no Edit.
    expect(editableKind("slack")).toBeNull();
    expect(editableKind("acme_crm")).toBeNull();
    // Names every object has, which a key check (`in`) would take for a kind.
    expect(editableKind("constructor")).toBeNull();
    expect(editableKind("toString")).toBeNull();
  });
});

describe("the Add a step menu", () => {
  it("lists every kind in its order", () => {
    expect(Object.keys(STEP_KINDS)).toEqual(["semantic_filter", "extract", "webhook", "bower", "slack", "log"]);
  });
});

describe("each step's role", () => {
  it("delivers for a webhook, an OpenBower, a Slack and a log step, and filters for a filter", () => {
    // As the contract gives them (`ACTION_KIND_FACTS`), and Activity's
    // "Add a delivery".
    expect(kindsOf(STEP_ROLE.DELIVERY)).toEqual(["webhook", "bower", "slack", "log"]);
    expect(kindsOf(STEP_ROLE.FILTER)).toEqual(["semantic_filter"]);
  });
});

describe("which steps have Send test", () => {
  it("is the ones that send to a receiver: a webhook, an OpenBower and a Slack step, not the log", () => {
    // As the contract gives them (`ACTION_KIND_FACTS`).
    const testable = Object.entries(STEP_KINDS).filter(([, kind]) => kind.testable);
    expect(testable.map(([name]) => name)).toEqual(["webhook", "bower", "slack"]);
  });
});
