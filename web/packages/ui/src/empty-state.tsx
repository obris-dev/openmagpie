import type { ReactNode } from "react";

/** The centered say-what-happened panel inside a page: an empty list, a
 * section with nothing yet. Actions ride as children. (A whole page that
 * has nothing to show is PageState.) */
export function EmptyState({ title, subtitle, children }: { title: string; subtitle?: ReactNode; children?: ReactNode }) {
  return (
    <div className="rounded-lg bg-surface p-10 text-center shadow">
      <p className="text-sm font-medium text-foreground">{title}</p>
      {subtitle && <div className="mx-auto mt-1 max-w-md text-sm text-muted">{subtitle}</div>}
      {children && <div className="mt-4 flex justify-center gap-2">{children}</div>}
    </div>
  );
}
