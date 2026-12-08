import type { ReactNode } from "react";
import { ArrowTopRightOnSquareIcon } from "@heroicons/react/20/solid";
import { cn } from "@magpie/ui";

/** A link that leaves the app (a post on its own site), opened in a new tab.
 * The text ends with the outbound icon, so it reads as leaving before the
 * click; a screen reader hears "opens in a new tab". The icon sits inline
 * with the last word, so it wraps with it. */
export function OutboundLink({ href, className, children }: { href: string; className?: string; children: ReactNode }) {
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" className={cn("hover:underline", className)}>
      {children}
      <ArrowTopRightOnSquareIcon aria-hidden className="ml-1 inline size-3.5 -translate-y-px align-middle text-muted" />
      <span className="sr-only"> (opens in a new tab)</span>
    </a>
  );
}
