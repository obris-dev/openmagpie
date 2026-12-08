import { cn } from "@magpie/ui";

/** A step's place in its watch's chain, in a small box: the watch page's
 * steps and a run's journey number them the same way. The current one (the
 * run being read) fills with the accent. Hidden from screen readers: the
 * step's name says "Step N" itself. */
export function StepNumber({ n, current = false }: { n: number; current?: boolean }) {
  return (
    <span
      aria-hidden
      className={cn(
        "flex size-6 shrink-0 items-center justify-center rounded-sm border text-xs tabular-nums",
        current ? "border-accent bg-accent font-semibold text-surface" : "border-hairline text-muted",
      )}
    >
      {n}
    </span>
  );
}
