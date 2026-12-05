// safeNext: a `?next=` value may only ever lead to a path on this origin.
import { describe, expect, it } from "vitest";

import { safeNext } from "./routes";

const ORIGIN = "http://localhost:3001";

describe("safeNext", () => {
  it.each([
    ["/feeds", "/feeds"],
    ["/feeds?tab=1#top", "/feeds?tab=1#top"],
    ["/", "/"],
    ["/logout-help", "/logout-help"],
  ])("keeps the same-origin path %j", (next, expected) => {
    expect(safeNext(next)).toBe(expected);
  });

  it.each([
    ["//evil.com"],
    ["/\\evil.com"],
    ["/\t/evil.com"],
    ["/\n/evil.com"],
    ["/\r/evil.com"],
    ["https://evil.com"],
    ["javascript:alert(1)"],
    ["evil.com"],
    [""],
    ["/logout"],
    ["/logout?x=1"],
    ["/logout/x"],
  ])("falls back for %j", (next) => {
    expect(safeNext(next)).toBe("/");
  });

  it("never yields a value the browser resolves off-origin", () => {
    const hostile = ["/\t/evil.com", "/\\\\evil.com", "/%09/evil.com", "/ /evil.com", "/\u0000/evil.com"];
    for (const next of hostile) {
      expect(new URL(safeNext(next), ORIGIN).origin).toBe(ORIGIN);
    }
  });
});
