import type { ComponentType, ReactNode } from "react";

/** The standard full-page say-what-happened: error boundaries, not-found
 * pages, and sections whose screens have not landed yet. */
export function PageState({
  icon: Icon,
  title,
  subtitle,
  children,
}: {
  icon?: ComponentType<{ className?: string }>;
  title: string;
  subtitle?: ReactNode;
  children?: ReactNode;
}) {
  return (
    <div className="p-6">
      <div className="mx-auto mt-16 max-w-md text-center">
        {Icon && <Icon aria-hidden className="mx-auto h-10 w-10 text-faint" />}
        <h1 className="mt-4 text-lg font-semibold text-foreground">{title}</h1>
        {subtitle && <p className="mt-2 text-sm text-muted">{subtitle}</p>}
        {children && <div className="mt-6 flex justify-center gap-3">{children}</div>}
      </div>
    </div>
  );
}
