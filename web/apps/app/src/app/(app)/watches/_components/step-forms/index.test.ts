import { describe, expect, it } from "vitest";

import { STEP_ROLE, kindsOf } from "../../_lib/step-forms";
import { editableKind } from ".";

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

describe("which steps have Send test", () => {
  it("is the deliveries, the ones that send somewhere: a webhook and an OpenBower step", () => {
    // The server's `delivery_action_kinds` (its built-ins), and Activity's
    // "Add a delivery".
    expect(kindsOf(STEP_ROLE.DELIVERY)).toEqual(["webhook", "bower"]);
    expect(kindsOf(STEP_ROLE.FILTER)).toEqual(["semantic_filter"]);
  });
});
