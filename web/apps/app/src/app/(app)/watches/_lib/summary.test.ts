import { describe, expect, it } from "vitest";

import { feedsLabel, stepsLabel } from "./summary";

const feed = (name: string) => ({ id: name, name });

describe("stepsLabel", () => {
  it("names each step in order and marks a digest", () => {
    const steps = [
      { kind: "semantic_filter", delivery: null },
      { kind: "webhook", delivery: "instant" as const },
      { kind: "log", delivery: "digest" as const },
    ];
    expect(stepsLabel(steps)).toBe("Filter → Webhook → Log (digest)");
  });

  it("shows a plugin's kind as named, and says when there are none", () => {
    expect(stepsLabel([{ kind: "slack_post", delivery: null }])).toBe("slack_post");
    expect(stepsLabel([])).toBe("No steps");
  });
});

describe("feedsLabel", () => {
  it("names the first two, then counts the rest", () => {
    expect(feedsLabel([feed("Homelab")])).toBe("Homelab");
    expect(feedsLabel([feed("Homelab"), feed("Rust"), feed("Go"), feed("Zig")])).toBe("Homelab, Rust +2");
    expect(feedsLabel([])).toBe("No feeds");
  });
});
