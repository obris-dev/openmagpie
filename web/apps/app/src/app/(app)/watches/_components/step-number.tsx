import { GripIcon, cn } from "@magpie/ui";

/** A step's place in its watch's chain, in a small box: the watch page's
 * steps and a run's journey number them the same way. The current one (the
 * run being read) fills with the brand teal. `grip`: its row is dragged by mouse,
 * so on hover (where a device hovers) the box shows a grip in the number's
 * place (its row carries `group`, as `LINK_ROW` does). Hidden from screen readers: the step's name says "Step N" itself,
 * and a move is the menu's. */
export function StepNumber({ n, current = false, grip = false }: { n: number; current?: boolean; grip?: boolean }) {
  return (
    <span
      aria-hidden
      className={cn(
        "flex size-6 shrink-0 items-center justify-center rounded-sm border text-xs tabular-nums",
        current ? "border-signal bg-signal font-semibold text-paper" : "border-hairline text-muted",
        grip && "group-hover:border-edge group-hover:text-foreground",
      )}
    >
      <span className={cn(grip && "group-hover:hidden")}>{n}</span>
      {grip && <GripIcon className="hidden size-4 group-hover:block" />}
    </span>
  );
}
