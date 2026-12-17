import type { ReactNode } from "react";
import { ArrowTopRightOnSquareIcon } from "@heroicons/react/20/solid";
import { cn } from "@magpie/ui";

/** A link opened in a new tab: one that leaves the app (a post on its own
 * site), or another of its pages kept beside this one (Settings, from a
 * step). The text starts with the outbound icon: the first thing the eye
 * meets, so it reads as a new tab before the click, and it can't be left alone on a
 * wrapped line or cut off by a clamp at the end. A screen reader hears
 * "opens in a new tab".
 *
 * `clamp` cuts a long title at two lines on the link itself, kept an inline
 * box: only as wide as its text (the space beside a short title isn't the
 * link), and its focus ring whole (an element's own clip never cuts its own
 * outline; a clamp on a line around it would). */
export function OutboundLink({
  href,
  clamp = false,
  className,
  children,
}: {
  href: string;
  clamp?: boolean;
  className?: string;
  children: ReactNode;
}) {
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className={cn("hover:underline", clamp && "line-clamp-2 align-top [display:-webkit-inline-box]", className)}
    >
      <ArrowTopRightOnSquareIcon aria-hidden className="mr-1.5 inline size-3.5 -translate-y-px align-middle text-muted" />
      {children}
      <span className="sr-only"> (opens in a new tab)</span>
    </a>
  );
}
