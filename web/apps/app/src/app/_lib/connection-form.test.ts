import { describe, expect, it } from "vitest";

import type { ConnectionWire } from "@magpie/schema";

import { CONNECTION_NAME_MAX, madeDefaultWrite, settingText } from "./connection-form";

describe("connection-form", () => {
  it("takes the name's limit from the contract", () => {
    expect(CONNECTION_NAME_MAX).toBe(255);
  });

  it("reads a setting as text, and anything else as empty", () => {
    expect(settingText({ a: "x", b: 3 }, "a")).toBe("x");
    expect(settingText({ a: "x", b: 3 }, "b")).toBe("");
    expect(settingText({}, "c")).toBe("");
  });

  it("makes one the default with its settings as read, so nothing else changes", () => {
    const saved: ConnectionWire = {
      id: "c1",
      kind: "llm",
      name: "Home",
      is_default: false,
      user_id: "u1",
      created_at: null,
      updated_at: null,
      settings: { base_url: "http://ollama.example.com:11434/v1", api_key: "***" },
    };
    expect(madeDefaultWrite("llm", saved)).toEqual({ kind: "llm", name: null, is_default: true, settings: saved.settings });
  });
});
