import type { ReactNode } from "react";
import Link from "next/link";

/** A page's title row (see DESIGN.md): a detail page's parent link above the
 * title, a one-line description under it, and the page's actions on the
 * right. */
export function PageHeader({
  title,
  description,
  parent,
  status,
  actions,
}: {
  title: string;
  description?: ReactNode;
  parent?: { label: string; href: string };
  status?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <header className="flex flex-wrap items-start gap-x-6 gap-y-3">
      <div className="min-w-0 flex-1">
        {parent && (
          <Link href={parent.href} className="text-sm font-medium text-accent hover:underline">
            {parent.label}
          </Link>
        )}
        <div className={parent ? "mt-1 flex min-w-0 items-center gap-3" : "flex min-w-0 items-center gap-3"}>
          <h1 className="truncate text-2xl font-semibold tracking-tight text-foreground">{title}</h1>
          {status}
        </div>
        {description && <p className="mt-1 text-sm text-muted">{description}</p>}
      </div>
      {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
    </header>
  );
}
