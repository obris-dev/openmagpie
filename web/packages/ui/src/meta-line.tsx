import type { ReactNode } from "react";

import { cn } from "./cn";

export type MetaLineItem = { key: string; content: ReactNode };

/** A line of values with a muted `|` between them (DESIGN.md, "Separators")
 * that wraps cleanly on a narrow screen: each item carries its own `|` on its
 * left, and the row is pulled left under a clipped edge, so the `|` of
 * whichever item starts a line is cut off and no line begins with one. An
 * item's own text can still wrap inside it. Only the sides clip, each edge
 * 4px out from the text: a linked item's focus ring and hit area stay whole
 * at either end while the `|` (further left) stays hidden. */
export function MetaLine({
  items,
  className,
  label,
  centered = false,
}: {
  items: MetaLineItem[];
  className?: string;
  /** Names the group for screen readers ("Filter runs"). */
  label?: string;
  /** Center each item and its `|` on the row: for a line holding a control
   * taller than text (a header's status beside its range picker). */
  centered?: boolean;
}) {
  if (items.length === 0) return null;
  return (
    <div role={label ? "group" : undefined} aria-label={label} className={cn("-mx-1 overflow-x-clip px-1", className)}>
      <ul className={cn("-ml-4 flex flex-wrap gap-y-0.5", centered && "items-center")}>
        {items.map((item) => (
          <li key={item.key} className={cn("relative min-w-0 pl-4", centered && "flex items-center")}>
            <span aria-hidden className={cn("absolute left-1.5", centered && "top-1/2 -translate-y-1/2")}>
              |
            </span>
            {item.content}
          </li>
        ))}
      </ul>
    </div>
  );
}
