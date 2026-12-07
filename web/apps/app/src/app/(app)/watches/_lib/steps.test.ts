import { describe, expect, it, vi } from "vitest";

import { describeStep, type StepWire } from "./steps";

/** A step as the API sends it; any kind fits the wire's plugin member, so no
 * cast is needed. */
function step(kind: string, config: Record<string, unknown>, detail = ""): StepWire {
  return { id: "s1", kind, rank: 0, config, created_at: null, summary: { detail } };
}

describe("describeStep", () => {
  it("shows a filter's threshold, reading and criteria", () => {
    const shown = describeStep(
      step("semantic_filter", { instructions: "Posts asking for help", threshold: 0.8, fetch_external_content: true }),
    );
    expect(shown).toEqual({
      label: "Filter",
      facts: ["Passes at 0.80", "Reads linked articles"],
      body: { kind: "quote", text: "Posts asking for help" },
    });
  });

  it("names a filter's model only when one is pinned", () => {
    const shown = describeStep(
      step("semantic_filter", {
        instructions: "x",
        threshold: 0.5,
        fetch_external_content: false,
        engine: { kind: "", model: "gpt-4o-mini" },
      }),
    );
    expect(shown.facts).toEqual(["Passes at 0.50", "Model gpt-4o-mini"]);
  });

  it("shows extract's fields as chips", () => {
    const shown = describeStep(
      step("extract", {
        fields: [
          { name: "service", description: "the service" },
          { name: "urgency", description: "how urgent" },
        ],
        fetch_external_content: false,
      }),
    );
    expect(shown.facts).toEqual(["2 fields"]);
    expect(shown.body).toEqual({ kind: "chips", items: ["service", "urgency"] });
  });

  it("shows a webhook's cadence, what it sends and its masked target", () => {
    const shown = describeStep(
      step("webhook", {
        url: "https://hooks.example.com/***",
        method: "POST",
        delivery: "digest",
        digest_interval_seconds: 3600,
        include_fields: ["title", "url"],
      }),
    );
    expect(shown).toEqual({
      label: "Webhook",
      facts: ["Digest every 1 h", "Sends title, url"],
      body: { kind: "code", text: "POST https://hooks.example.com/***" },
    });
  });

  it("shows a log step and an OpenBower step", () => {
    expect(describeStep(step("log", { prefix: "[watch]", delivery: "instant" }))).toEqual({
      label: "Log",
      facts: ["Instant", "Logs every field"],
      body: { kind: "code", text: "[watch]" },
    });
    expect(
      describeStep(step("bower", { url: "https://bower.example.com/***", columns: { c_title: "title" }, delivery: "instant" })),
    ).toEqual({ label: "OpenBower", facts: ["Instant", "1 column"], body: { kind: "code", text: "https://bower.example.com/***" } });
  });

  it("reports a built-in config that doesn't fit its contract, and shows the server's summary", () => {
    const error = vi.spyOn(console, "error").mockImplementation(() => {});
    expect(describeStep(step("webhook", {}, "POST hooks.example.com"))).toEqual({
      label: "Webhook",
      facts: [],
      body: { kind: "quote", text: "POST hooks.example.com" },
    });
    expect(error).toHaveBeenCalledWith("contract mismatch in a webhook step:", expect.anything());
    error.mockRestore();
  });

  it("shows a plugin's step by its kind and the server's summary", () => {
    expect(describeStep(step("slack_post", { channel: "#x" }, "posts to #x"))).toEqual({
      label: "slack_post",
      facts: [],
      body: { kind: "quote", text: "posts to #x" },
    });
    expect(describeStep(step("slack_post", {})).body).toEqual({ kind: "none" });
  });
});
