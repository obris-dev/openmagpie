import type { ReactNode } from "react";

/** The Feeds pages' width and spacing. */
export function FeedsPageFrame({ children }: { children: ReactNode }) {
  return (
    <div className="p-6">
      <div className="mx-auto w-full max-w-5xl space-y-6 pb-24 pt-2">{children}</div>
    </div>
  );
}
