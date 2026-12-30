import type { ComponentType } from "react";
import { SparklesIcon, TableCellsIcon } from "@heroicons/react/24/outline";
import { webRoutes } from "@magpie/api-utils";
import { SlackIcon, WebhookIcon } from "@magpie/ui";

/** One area of Settings: its name (the sidebar item, and the page's title
 * unless it has its own `title`), its route, its icon, and the group it's
 * listed under. */
export type SettingsArea = {
  name: string;
  title?: string;
  href: string;
  icon: ComponentType<{ className?: string }>;
  group: string;
};

/** What Settings is called (the account menu item, its sidebar's label, the
 * line above an area's drawer title), and its sidebar's way back. */
export const SETTINGS_TITLE = "Settings";
export const SETTINGS_BACK = "Back to app";

/** Settings | LLM | Connections, titled "LLM connections". */
export const LLM_AREA: SettingsArea = {
  name: "Connections",
  title: "LLM connections",
  href: webRoutes.settingsLlm,
  icon: SparklesIcon,
  group: "LLM",
};

export const WEBHOOKS_AREA: SettingsArea = {
  name: "Webhooks",
  href: webRoutes.settingsWebhooks,
  icon: WebhookIcon,
  group: "Sending",
};

/** Settings | Sending | Slack: the account's Slack workspaces. */
export const SLACK_AREA: SettingsArea = {
  name: "Slack",
  href: webRoutes.settingsSlack,
  icon: SlackIcon,
  group: "Sending",
};

export const OPENBOWER_AREA: SettingsArea = {
  name: "OpenBower",
  href: webRoutes.settingsOpenBower,
  icon: TableCellsIcon,
  group: "Sending",
};

/** Every area of Settings, in sidebar order, grouped. Adding one is a line
 * here and its page under `settings/`. `/settings` opens the first. */
export const SETTINGS_AREAS: readonly SettingsArea[] = [LLM_AREA, WEBHOOKS_AREA, SLACK_AREA, OPENBOWER_AREA];

/** Whether `pathname` is `route` or a page under it: `/settings/webhooks`
 * is within `/settings`, `/settingsx` isn't. */
export function isWithin(pathname: string, route: string): boolean {
  return pathname === route || pathname.startsWith(`${route}/`);
}

/** What an area's page and drawers are titled ("Webhooks", "LLM connections"). */
export function areaTitle(area: SettingsArea): string {
  return area.title ?? area.name;
}

/** An area page's browser title: "Webhooks | Settings | OpenMagpie". */
export function settingsPageTitle(area: SettingsArea): string {
  return `${areaTitle(area)} | ${SETTINGS_TITLE} | OpenMagpie`;
}

/** The areas as the sidebar's sections, one per group, in order. */
export function settingsSections(pathname: string) {
  const groups = [...new Set(SETTINGS_AREAS.map((area) => area.group))];
  return groups.map((heading) => ({
    heading,
    items: SETTINGS_AREAS.filter((area) => area.group === heading).map((area) => ({
      name: area.name,
      href: area.href,
      icon: area.icon,
      current: isWithin(pathname, area.href),
    })),
  }));
}
