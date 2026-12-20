"use client";

import { useState, type ReactNode } from "react";

import { cn } from "./cn";

/** A short reason shown over a control while it's hovered or focused, for a
 * mouse and a keyboard alike (Escape hides it). It adds to a reason already
 * on the page, never stands in for one: a phone never sees it, and it isn't
 * read out (the control's `aria-describedby` names the visible reason). It
 * floats, so it has a menu's border, radius and shadow. With no `content`,
 * only `children`. */
export function Tooltip({
  content,
  children,
  className,
}: {
  content?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  const [shown, setShown] = useState(false);
  if (!content) return <>{children}</>;
  return (
    <span
      className={cn("relative inline-flex flex-col", className)}
      onMouseEnter={() => setShown(true)}
      onMouseLeave={() => setShown(false)}
      onFocus={() => setShown(true)}
      onBlur={() => setShown(false)}
      onKeyDown={(event) => {
        // Hides the tooltip only: the drawer or dialog around it stays open.
        if (event.key !== "Escape" || !shown) return;
        event.stopPropagation();
        setShown(false);
      }}
    >
      {children}
      {shown && (
        <span
          aria-hidden
          className="pointer-events-none absolute bottom-full left-0 z-50 mb-2 w-max max-w-64 rounded-lg border border-hairline bg-surface px-2.5 py-1.5 text-xs text-foreground shadow-lg"
        >
          {content}
        </span>
      )}
    </span>
  );
}
