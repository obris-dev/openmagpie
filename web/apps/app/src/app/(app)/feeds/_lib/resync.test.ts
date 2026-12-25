import { describe, expect, it } from "vitest";

import { allSourcesDisplay, tally } from "./resync";

const result = (rewound: number, advanced: number, unchanged: number) =>
  ({ rewound, advanced, unchanged }) as Parameters<typeof tally>[0];

describe("a resync's toast", () => {
  it("counts sources, never posts, one part per kind of move", () => {
    expect(tally(result(2, 1, 0))).toBe("2 sources collect posts again | 1 source skips ahead");
    expect(tally(result(1, 0, 3))).toBe("1 source collects posts again | 3 sources are already there");
  });

  it("says they're already there when nothing moved", () => {
    expect(tally(result(0, 0, 0))).toBe("Already there");
  });

  it("names a whole feed's sources", () => {
    expect(allSourcesDisplay(1)).toBe("its 1 source");
    expect(allSourcesDisplay(40)).toBe("all 40 sources");
  });
});
