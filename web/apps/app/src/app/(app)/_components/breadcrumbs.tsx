import Link from "next/link";

export type Crumb = { label: string; href: string };

/** The back trail above a detail page's title: the first hop reads as a
 * back affordance (‹ Feeds), deeper hops join with slashes, and every crumb
 * is a link. */
export function Breadcrumbs({ trail }: { trail: Crumb[] }) {
  return (
    <nav aria-label="Breadcrumb" className="text-xs font-semibold uppercase tracking-wide text-faint">
      <ol className="flex items-center gap-1.5">
        {trail.map((crumb, index) => (
          <li key={crumb.href} className="flex items-center gap-1.5">
            <span aria-hidden>{index === 0 ? "‹" : "/"}</span>
            <Link href={crumb.href} className="hover:text-foreground">
              {crumb.label}
            </Link>
          </li>
        ))}
      </ol>
    </nav>
  );
}
