import type { ReactNode } from "react";

/** Every signed-in page's width and spacing (see DESIGN.md). */
export function PageFrame({ children }: { children: ReactNode }) {
  return <div className="mx-auto w-full max-w-6xl space-y-8 px-4 pb-24 pt-8 sm:px-6 lg:px-8">{children}</div>;
}
