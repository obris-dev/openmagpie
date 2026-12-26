import { describe, expect, it } from "vitest";

import { INTERVAL_UNIT } from "@/app/_lib/interval";

import { judgeSinceProblem, judgeSinceValue } from "./judge-since";

const hours = (amount: string) => ({ amount, unit: INTERVAL_UNIT.HOURS });
const minutes = (amount: string) => ({ amount, unit: INTERVAL_UNIT.MINUTES });

describe("starting a watch with earlier posts", () => {
  it("sends minutes", () => {
    expect(judgeSinceValue(hours("2"))).toBe("120m");
    expect(judgeSinceValue(minutes("45"))).toBe("45m");
  });

  it("goes back up to a day", () => {
    expect(judgeSinceProblem(hours("24"))).toBe("");
    expect(judgeSinceProblem(hours("25"))).toBe("Choose up to 24 hours.");
  });
});
