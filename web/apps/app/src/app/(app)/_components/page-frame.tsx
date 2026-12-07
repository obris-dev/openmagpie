import type { ReactNode } from "react";

import { cn } from "@magpie/ui";

/** How wide a page's content gets (see DESIGN.md, "Views"): a list page is
 * narrower, so its header, actions, table and footer share one edge and a row
 * stays one easy eye movement across however few its columns. */
export const PAGE_WIDTH = { PAGE: "max-w-6xl", LIST: "max-w-4xl" } as const;
type PageWidth = (typeof PAGE_WIDTH)[keyof typeof PAGE_WIDTH];

/** Every signed-in page's width and spacing. */
export function PageFrame({ children, width = PAGE_WIDTH.PAGE }: { children: ReactNode; width?: PageWidth }) {
  // Left-aligned against the sidebar, never centered: content starts at the
  // same spot on every page, and a narrower page just ends sooner.
  return <div className={cn("w-full space-y-8 px-4 pb-24 pt-8 sm:px-6 lg:px-8", width)}>{children}</div>;
}
