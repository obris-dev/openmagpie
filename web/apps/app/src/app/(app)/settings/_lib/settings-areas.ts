import type { ComponentType } from "react";
import { TableCellsIcon } from "@heroicons/react/24/outline";
import { webRoutes } from "@magpie/api-utils";
import { ConnectionKindSchema } from "@magpie/schema";
import { WebhookIcon } from "@magpie/ui";

import { CONNECTION_KINDS_WEB, type ListedConnectionKind } from "@/app/_lib/connection-kinds";
import { SETTINGS_GROUP, type SettingsGroup } from "@/app/_lib/settings-groups";

/** One area of Settings: its name (the sidebar item, and the page's title
 * unless it has its own `title`), its route, its icon, and the group it's
 * listed under. */
export type SettingsArea = {
  name: string;
  title?: string;
  href: string;
  icon: ComponentType<{ className?: string }>;
  group: SettingsGroup;
};

/** What Settings is called (the account menu item, its sidebar's label, the
 * line above an area's drawer title), and its sidebar's way back. */
export const SETTINGS_TITLE = "Settings";
export const SETTINGS_BACK = "Back to app";

/** A connection kind's area (Settings | LLM | Connections, titled "LLM
 * connections"; Settings | Sending | Slack), from its entry. */
export function connectionArea(kind: ListedConnectionKind): SettingsArea {
  return { ...CONNECTION_KINDS_WEB[kind].area, href: webRoutes.settingsConnections(kind) };
}

export const WEBHOOKS_AREA: SettingsArea = {
  name: "Webhooks",
  href: webRoutes.settingsWebhooks,
  icon: WebhookIcon,
  group: SETTINGS_GROUP.SENDING,
};

export const OPENBOWER_AREA: SettingsArea = {
  name: "OpenBower",
  href: webRoutes.settingsOpenBower,
  icon: TableCellsIcon,
  group: SETTINGS_GROUP.SENDING,
};

/** Every area of Settings, in sidebar order, grouped. Adding one is a line
 * here and its page under `settings/` (a connection kind's is the one
 * `settings/[kind]` page, and every listed kind has its line here, held by a
 * test). `/settings` opens the first. */
export const SETTINGS_AREAS: readonly SettingsArea[] = [
  connectionArea(ConnectionKindSchema.enum.llm),
  WEBHOOKS_AREA,
  connectionArea(ConnectionKindSchema.enum.slack),
  OPENBOWER_AREA,
];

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
