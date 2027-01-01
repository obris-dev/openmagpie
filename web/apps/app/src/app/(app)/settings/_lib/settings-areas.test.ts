import { describe, expect, it } from "vitest";

import { CONNECTION_KINDS_WEB, isListedConnectionKind } from "@/app/_lib/connection-kinds";
import { SETTINGS_AREAS, areaTitle, connectionArea, settingsPageTitle, settingsSections } from "./settings-areas";

const LISTED = Object.keys(CONNECTION_KINDS_WEB).filter(isListedConnectionKind);

describe("Settings' areas", () => {
  it("lists every connection kind with a page of its own, once", () => {
    for (const kind of LISTED) {
      const href = connectionArea(kind).href;
      expect(SETTINGS_AREAS.filter((area) => area.href === href)).toHaveLength(1);
    }
    expect(new Set(SETTINGS_AREAS.map((area) => area.href)).size).toBe(SETTINGS_AREAS.length);
  });

  it("titles an area by its own title, else its name", () => {
    expect(areaTitle(connectionArea("llm"))).toBe("LLM connections");
    expect(settingsPageTitle(connectionArea("slack"))).toBe("Slack | Settings | OpenMagpie");
  });

  it("groups the sidebar in order, marking the page it's on", () => {
    const sections = settingsSections("/settings/slack");
    expect(sections.map((section) => section.heading)).toEqual(["LLM", "Sending"]);
    expect(sections[1]?.items.map((item) => [item.name, item.current])).toEqual([
      ["Webhooks", false],
      ["Slack", true],
      ["OpenBower", false],
    ]);
  });
});
