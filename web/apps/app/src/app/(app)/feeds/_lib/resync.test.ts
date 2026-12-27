import { describe, expect, it } from "vitest";

import { COLLECT_FROM } from "./collect-from";
import { allSourcesDisplay, resumeNotice } from "./resync";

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

describe("a resync's names", () => {
  it("names a whole feed's sources", () => {
    expect(allSourcesDisplay(1)).toBe("its 1 source");
    expect(allSourcesDisplay(40)).toBe("all 40 sources");
  });
});
