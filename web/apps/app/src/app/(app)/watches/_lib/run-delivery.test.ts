import type { WatchActionDeliveryWire } from "@magpie/schema";
import { describe, expect, it } from "vitest";

import { carriedLabel, deliveryFacts } from "./run-delivery";

function attempt(over: Partial<WatchActionDeliveryWire> = {}): WatchActionDeliveryWire {
  // Typed, not cast: a field the wire gains is a type error here until it's set.
  const base: WatchActionDeliveryWire = {
    id: "01D",
    watch_id: "01W",
    action_id: "01A",
    delivery: "digest",
    method: "POST",
    state: "succeeded",
    target_host: "hooks.example.com",
    http_status: 200,
    item_count: 1,
    attempt: 1,
    error: "",
    created_at: "2026-12-09T10:00:00Z",
    started_at: "2026-12-09T10:00:00Z",
    completed_at: "2026-12-09T10:00:01Z",
  };
  return { ...base, ...over };
}

describe("deliveryFacts", () => {
  it("says where a delivery that went through was delivered and how it was answered", () => {
    expect(deliveryFacts(attempt({ http_status: 200 }))).toEqual([
      { label: "Delivered to", value: "POST hooks.example.com" },
      { label: "Result", value: "HTTP 200" },
    ]);
  });

  it("shows how a failed attempt was answered", () => {
    expect(deliveryFacts(attempt({ state: "failed", http_status: 401 }))).toEqual([
      { label: "Tried", value: "POST hooks.example.com" },
      { label: "Result", value: "HTTP 401" },
    ]);
  });

  it("leaves out a status the call never got", () => {
    expect(deliveryFacts(attempt({ state: "errored", http_status: null }))).toEqual([
      { label: "Tried", value: "POST hooks.example.com" },
    ]);
  });

  it("names the batch only when it held more than this post", () => {
    expect(deliveryFacts(attempt({ item_count: 12 }))).toContainEqual({ label: "In a batch of", value: "12 posts" });
    expect(deliveryFacts(attempt({ item_count: 1 })).map((f) => f.label)).not.toContain("In a batch of");
  });

  it("says nowhere without a host, and nothing without an attempt", () => {
    expect(deliveryFacts(attempt({ target_host: "" }))).toEqual([{ label: "Result", value: "HTTP 200" }]);
    expect(deliveryFacts(null)).toEqual([]);
  });
});

describe("carriedLabel", () => {
  it("reads by how the attempt went", () => {
    expect(carriedLabel(attempt())).toBe("What it delivered");
    expect(carriedLabel(attempt({ state: "failed" }))).toBe("What it tried to send");
    expect(carriedLabel(attempt({ state: "errored" }))).toBe("What it tried to send");
    expect(carriedLabel(attempt({ state: "pending" }))).toBe("What it's sending");
  });
});
