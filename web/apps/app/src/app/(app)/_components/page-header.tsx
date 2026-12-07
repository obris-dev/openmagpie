import type { ReactNode } from "react";
import Link from "next/link";

/** A page's title row (see DESIGN.md): a detail page's parent link on its
 * own line above, then the title with the page's actions on the right,
 * their tops level with the title's, and a one-line description under the
 * title. The actions never move when a description comes or goes. */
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
    <header>
      {parent && (
        <Link href={parent.href} className="mb-1 inline-block text-sm font-medium text-accent hover:underline">
          {parent.label}
        </Link>
      )}
      <div className="flex flex-wrap items-start gap-x-6 gap-y-3">
        <div className="min-w-0 flex-1">
          <div className="flex min-w-0 items-center gap-3">
            <h1 className="truncate text-2xl font-semibold tracking-tight text-foreground">{title}</h1>
            {status}
          </div>
          {description && <p className="mt-1 text-sm text-muted">{description}</p>}
        </div>
        {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
      </div>
    </header>
  );
}
