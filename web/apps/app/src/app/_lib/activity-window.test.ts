import { WatchActivityWindowSchema } from "@magpie/schema";
import { describe, expect, it } from "vitest";

import { windowLabel } from "./activity-window";

describe("windowLabel", () => {
  it("labels every window the contract has", () => {
    for (const window of WatchActivityWindowSchema.options) {
      expect(windowLabel(window), window).toMatch(/\S/);
    }
    expect(windowLabel(WatchActivityWindowSchema.enum["7d"])).toBe("Last 7 days");
  });
});
