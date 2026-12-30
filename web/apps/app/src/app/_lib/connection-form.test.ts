import { describe, expect, it } from "vitest";

import { CONNECTION_NAME_MAX, settingText } from "./connection-form";

describe("connection-form", () => {
  it("takes the name's limit from the contract", () => {
    expect(CONNECTION_NAME_MAX).toBe(255);
  });

  it("reads a setting as text, and anything else as empty", () => {
    expect(settingText({ a: "x", b: 3 }, "a")).toBe("x");
    expect(settingText({ a: "x", b: 3 }, "b")).toBe("");
    expect(settingText({}, "c")).toBe("");
  });
});
