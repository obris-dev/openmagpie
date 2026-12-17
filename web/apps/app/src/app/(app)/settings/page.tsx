import { redirect } from "next/navigation";

import { SETTINGS_AREAS } from "./_lib/settings-areas";

/** Settings opens on its first area: the account menu's link always lands
 * on a real page, never an overview of the areas. */
export default function SettingsPage() {
  redirect(SETTINGS_AREAS[0]!.href);
}
