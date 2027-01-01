import { describe, expect, it } from "vitest";

import { inUseCodeOf, inUseRefusalOf } from "./in-use-refusal";

const refusal = {
  resource_kind: "slack_connection",
  error: "slack_connection_in_use",
  detail: "Point the steps that post through it at another Slack connection, or remove them, first.",
  watch_count: 2,
  watches: [{ watch_id: "w1", watch_name: "Launches", step_count: 1 }],
  next_cursor: null,
};

describe("a delete refused while in use", () => {
  it("reads its own kind's refusal, by its code", () => {
    expect(inUseRefusalOf(refusal, "slack_connection")).toMatchObject({ watch_count: 2, watches: refusal.watches });
  });

  it("reads an older server's refusal, which names no resource kind", () => {
    const older: Record<string, unknown> = { ...refusal };
    delete older.resource_kind;
    expect(inUseRefusalOf(older, "slack_connection")).toMatchObject({ watch_count: 2 });
  });

  it("ignores another kind's refusal", () => {
    expect(inUseRefusalOf(refusal, "llm_connection")).toBeNull();
  });

  it("ignores a body that isn't an in-use refusal", () => {
    expect(inUseRefusalOf({ error: "default_delete_refused", detail: "Make another the default first." }, "llm_connection")).toBeNull();
    expect(inUseRefusalOf(null, "llm_connection")).toBeNull();
  });

  it("counts at least one watch", () => {
    expect(inUseRefusalOf({ ...refusal, watch_count: 0, watches: [] }, "slack_connection")?.watch_count).toBe(1);
  });

  it("knows every resource kind's code", () => {
    expect(inUseCodeOf("webhook")).toBe("webhook_in_use");
    expect(inUseCodeOf("openbower_signal")).toBe("openbower_signal_in_use");
  });
});
