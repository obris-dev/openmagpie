import { describe, expect, it } from "vitest";

import { formatCompactCount, formatCount } from "./number-format";

describe("formatCount", () => {
  it.each([
    [0, "0"],
    [999, "999"],
    [1093, "1,093"],
    [1234567, "1,234,567"],
  ])("%i reads %s", (n, expected) => {
    expect(formatCount(n)).toBe(expected);
  });

  it("ignores the runtime's own locale", () => {
    // What a German browser would render with a bare toLocaleString().
    expect((1093).toLocaleString("de-DE")).toBe("1.093");
    expect(formatCount(1093)).toBe("1,093");
  });
});

describe("formatCompactCount", () => {
  it.each([
    [0, "0"],
    [999, "999"],
    [9999, "9,999"],
    [10000, "10K"],
    [12345, "12.3K"],
    [394000, "394K"],
    [1234567, "1.2M"],
  ])("%i reads %s", (n, expected) => {
    expect(formatCompactCount(n)).toBe(expected);
  });
});
