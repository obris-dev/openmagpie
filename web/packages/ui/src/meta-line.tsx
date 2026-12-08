import type { ReactNode } from "react";

import { cn } from "./cn";

export type MetaLineItem = { key: string; content: ReactNode };

/** A line of values with a muted `|` between them (DESIGN.md, "Separators")
 * that wraps cleanly on a narrow screen: each item carries its own `|` on its
 * left, and the row is pulled left under a clipped edge, so the `|` of
 * whichever item starts a line is cut off and no line begins with one. An
 * item's own text can still wrap inside it. */
export function MetaLine({
  items,
  className,
  label,
}: {
  items: MetaLineItem[];
  className?: string;
  /** Names the group for screen readers ("Filter runs"). */
  label?: string;
}) {
  if (items.length === 0) return null;
  return (
    <div role={label ? "group" : undefined} aria-label={label} className={cn("overflow-hidden", className)}>
      <ul className="-ml-4 flex flex-wrap gap-y-0.5">
        {items.map((item) => (
          <li key={item.key} className="relative min-w-0 pl-4">
            <span aria-hidden className="absolute left-1.5">
              |
            </span>
            {item.content}
          </li>
        ))}
      </ul>
    </div>
  );
}
