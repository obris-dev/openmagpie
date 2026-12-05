"use client";

import { useId, type ReactNode } from "react";

/** A titled block of a detail page (see DESIGN.md): the heading with an
 * optional count and action, a hairline under it, then the content. Sections
 * are separated by space, never boxed. */
export function Section({
  title,
  count,
  action,
  children,
}: {
  title: string;
  count?: number;
  action?: ReactNode;
  children: ReactNode;
}) {
  const headingId = useId();
  return (
    <section aria-labelledby={headingId}>
      <div className="flex items-center justify-between gap-3 border-b border-hairline pb-2">
        <h2 id={headingId} className="text-base font-semibold text-foreground">
          {title}
          {count !== undefined && <span className="ml-2 font-normal text-muted">{count}</span>}
        </h2>
        {action}
      </div>
      {children}
    </section>
  );
}
