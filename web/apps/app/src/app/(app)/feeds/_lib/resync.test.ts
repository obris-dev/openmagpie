import { describe, expect, it } from "vitest";

import { COLLECT_FROM } from "./collect-from";
import { allSourcesDisplay, resumeNotice, tally } from "./resync";

const result = (rewound: number, advanced: number, unchanged: number) =>
  ({ rewound, advanced, unchanged }) as Parameters<typeof tally>[0];

describe("a resume with a time's notice", () => {
  it("says nothing when the sources moved", () => {
    expect(resumeNotice("2026-12-27T05:00:00Z", "2026-12-27T05:00:00.000Z")).toBeNull();
  });

  it("says the sources weren't moved and how to collect what it missed, never to update a server", () => {
    const notice = resumeNotice(null, "2026-12-27T05:00:00.000Z");
    expect(notice).toEqual({
      title: "Resumed from now",
      body: "Its sources weren't moved. Resync the feed to collect the posts it missed.",
    });
    expect(notice?.body).not.toMatch(/server/i);
  });

  it("says nothing when now was chosen: that's what a resume does", () => {
    expect(resumeNotice(null, COLLECT_FROM.NOW)).toBeNull();
  });
});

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
