import { describe, expect, it } from "vitest";

import { matchRuns, searchGroups } from "./search-groups";

const GROUPS = [
  { heading: "The post", items: ["content", "url", "external_url"] },
  { heading: "Step 1 | Extract", items: ["company", "role"] },
  { heading: "Step 4 | Extract", items: ["salary"] },
];
const search = (query: string) => searchGroups(GROUPS, query, (item) => item);

describe("searchGroups", () => {
  it("keeps every group with no query", () => {
    expect(search(" ")).toBe(GROUPS);
  });

  it("shows a whole group when the words match its heading", () => {
    expect(search("step 1")).toEqual([GROUPS[1]]);
    expect(search("extract")).toEqual([GROUPS[1], GROUPS[2]]);
    expect(search("POST")).toEqual([GROUPS[0]]);
  });

  it("otherwise shows the matching items under their heading", () => {
    expect(search("url")).toEqual([{ heading: "The post", items: ["url", "external_url"] }]);
    expect(search("nothing")).toEqual([]);
  });
});

describe("matchRuns", () => {
  it("marks each word that matched, ignoring case", () => {
    expect(matchRuns("external_url", "URL")).toEqual([
      { text: "external_", match: false },
      { text: "url", match: true },
    ]);
    expect(matchRuns("Step 1 | Extract", "step 1")).toEqual([
      { text: "Step", match: true },
      { text: " ", match: false },
      { text: "1", match: true },
      { text: " | Extract", match: false },
    ]);
    expect(matchRuns("title", "")).toEqual([{ text: "title", match: false }]);
  });
});
