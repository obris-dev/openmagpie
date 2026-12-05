import type { ReactNode } from "react";

/** Nothing here yet, said quietly: a dashed outline with one line and,
 * optionally, a hint or an action (see DESIGN.md, "Empty states"). A whole
 * page that has nothing to show is PageState. */
export function EmptyState({ title, subtitle, children }: { title: string; subtitle?: ReactNode; children?: ReactNode }) {
  return (
    <div className="rounded-lg border border-dashed border-edge px-6 py-10 text-center">
      <p className="text-sm font-medium text-foreground">{title}</p>
      {subtitle && <div className="mx-auto mt-1 max-w-md text-sm text-muted">{subtitle}</div>}
      {children && <div className="mt-4 flex justify-center gap-2">{children}</div>}
    </div>
  );
}
