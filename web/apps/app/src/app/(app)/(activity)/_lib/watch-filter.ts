import type { ActivityWatch } from "@magpie/schema";

/** How many watches the filter's menu lists at once, as the Add a feed menu
 * lists one page: typing narrows past it. */
export const WATCH_MENU_CAP = 50;

/** The watches the filter's menu lists for `query`: those whose name holds
 * it (any case), by name, at most `WATCH_MENU_CAP`. */
export function watchChoices(watches: readonly ActivityWatch[], query: string): ActivityWatch[] {
  const words = query.trim().toLowerCase();
  return [...watches]
    .filter((watch) => !words || watch.name.toLowerCase().includes(words))
    .sort((a, b) => a.name.localeCompare(b.name))
    .slice(0, WATCH_MENU_CAP);
}
