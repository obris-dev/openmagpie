import type { ActivityWatch } from "@magpie/schema";
import { describe, expect, it } from "vitest";

import { WATCH_MENU_CAP, watchChoices } from "./watch-filter";

const watch = (id: string, name: string): ActivityWatch => ({ id, name, is_active: true });

describe("watchChoices", () => {
  it("lists the watches by name, narrowed by any-case words in the name", () => {
    const watches = [watch("w2", "Show HN launches"), watch("w1", "Hiring leads"), watch("w3", "hn comments")];
    expect(watchChoices(watches, "").map((w) => w.id)).toEqual(["w1", "w3", "w2"]);
    expect(watchChoices(watches, " HN ").map((w) => w.id)).toEqual(["w3", "w2"]);
    expect(watchChoices(watches, "nothing")).toEqual([]);
  });

  it("lists at most one menu's worth; typing narrows past it", () => {
    const many = Array.from({ length: WATCH_MENU_CAP + 5 }, (_, n) => watch(`w${n}`, `Watch ${String(n).padStart(3, "0")}`));
    expect(watchChoices(many, "")).toHaveLength(WATCH_MENU_CAP);
    expect(watchChoices(many, "054").map((w) => w.name)).toEqual(["Watch 054"]);
  });
});
