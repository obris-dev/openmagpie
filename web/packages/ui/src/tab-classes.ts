import { cn } from "./cn";

/** The one height a tab bar and a heading beside it share (a tab's label,
 * its 8px foot and its 2px underline), so their hairlines meet in one line.
 * Every tab bar (a page's route `Tabs`, a drawer's `PanelTabs`) and a
 * heading level with one read it from here; none states it again. */
export const TAB_ROW_HEIGHT = "h-[30px]";

/** A tab, the same in every tab bar: its height (44px on a phone, a touch
 * target; nothing sits beside the bar there), its label and count at its
 * foot, the open one underlined in the brand teal, the focus ring drawn inside
 * it (a scrolling row clips what pokes out). */
export function tabClasses(open: boolean): string {
  return cn(
    TAB_ROW_HEIGHT,
    "max-sm:h-11 max-sm:min-w-11",
    "flex items-end justify-center gap-1.5 whitespace-nowrap rounded-t-sm border-b-2 pb-2 text-sm font-medium",
    "focus-visible:-outline-offset-2",
    open ? "border-signal text-foreground" : "border-transparent text-muted hover:text-foreground",
  );
}
