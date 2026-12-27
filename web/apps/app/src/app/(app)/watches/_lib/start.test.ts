import { describe, expect, it } from "vitest";

import { startNotice } from "./start";

describe("startNotice", () => {
  it("says the earlier posts weren't run when a start asked for them and none were queued", () => {
    expect(startNotice(null, "2h")).toEqual({ title: "Started from now", body: "Its earlier posts weren't run." });
  });

  it("says nothing when they were queued, or none were asked for", () => {
    expect(startNotice("b1", "2h")).toBeNull();
    expect(startNotice(null, null)).toBeNull();
  });
});
