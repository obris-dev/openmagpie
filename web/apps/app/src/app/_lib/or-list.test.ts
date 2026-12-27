import { describe, expect, it } from "vitest";

import { orList } from "./or-list";

describe("words as one choice", () => {
  it("joins with or, and commas before the last two", () => {
    expect(orList([])).toBe("");
    expect(orList(["Webhook"])).toBe("Webhook");
    expect(orList(["Webhook", "OpenBower"])).toBe("Webhook or OpenBower");
    expect(orList(["Webhook", "OpenBower", "Log"])).toBe("Webhook, OpenBower or Log");
  });
});
