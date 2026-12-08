import type { ReactNode } from "react";

import { cn } from "./cn";

/** A detail page's facts as label / value pairs (see DESIGN.md, "Detail"):
 * the label small and muted, the value at body size. A grid, one column by
 * default; pass column classes (e.g. `grid-cols-2 lg:grid-cols-1`) to spread
 * the pairs across a wide, short space. */
export function DescriptionList({
  items,
  className,
}: {
  items: { label: string; value: ReactNode }[];
  className?: string;
}) {
  return (
    <dl className={cn("grid gap-x-6 gap-y-4 text-sm", className)}>
      {/* Keyed by place too: labels can repeat (a plugin's result keys sit
          beside the run's own facts). */}
      {items.map((item, index) => (
        <div key={`${index}:${item.label}`}>
          <dt className="text-xs font-medium text-muted">{item.label}</dt>
          <dd className="mt-1 text-foreground [overflow-wrap:anywhere]">{item.value}</dd>
        </div>
      ))}
    </dl>
  );
}
