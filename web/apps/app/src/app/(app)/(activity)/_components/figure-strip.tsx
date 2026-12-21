"use client";

import Link from "next/link";
import { CompactCount, cn } from "@magpie/ui";

import { useSwitchInPlace, type PrepareSwitch } from "@/app/_lib/use-switch-in-place";

/** One figure: its count over its word, and the list it opens. */
export type Figure = {
  key: string;
  label: string;
  href: string;
  count?: number;
  /** Its change against the range before ("▲ 18%"), muted; none when there's nothing to compare. */
  change?: string | null;
  current: boolean;
  danger?: boolean;
};

/** Activity's figures, which are also its tabs (DESIGN.md, "Activity"): the
 * top of the Activity card, cells between hairlines, each a big count (and
 * its change, muted) over its word, linking to its list; the open one tinted and underlined in the accent, a danger count in
 * red. Four across from `sm`, two by two on a phone (an odd last cell
 * takes the row). Switches in place, as tabs do (`useSwitchInPlace`). A
 * count left out (the figures couldn't be read) leaves the word alone. */
export function FigureStrip({ figures, label, prepare }: { figures: Figure[]; label: string; prepare?: PrepareSwitch }) {
  const select = useSwitchInPlace(prepare);
  return (
    // No space under it: the open figure's underline sits on the list it opens.
    <nav aria-label={label}>
      {/* The hairlines between cells are the strip's own color through a 1px gap; the card draws its border. */}
      <ul className="grid grid-cols-2 gap-px bg-hairline sm:auto-cols-fr sm:grid-flow-col sm:grid-cols-none">
        {figures.map((figure, index) => (
          <li
            key={figure.key}
            className={cn("min-w-0 bg-canvas", index === figures.length - 1 && index % 2 === 0 && "col-span-2 sm:col-span-1")}
          >
            <Link
              href={figure.href}
              onClick={(event) => void select(event, figure.href)}
              aria-current={figure.current ? "page" : undefined}
              className={cn(
                "relative block px-4 py-3 hover:bg-wash/60",
                figure.current && "bg-wash/70 after:absolute after:inset-x-0 after:bottom-0 after:h-0.5 after:bg-accent",
              )}
            >
              <span className="flex items-baseline gap-2">
                <span
                  className={cn(
                    "text-xl leading-[26px] font-semibold tabular-nums",
                    figure.danger && (figure.count ?? 0) > 0 ? "text-danger" : "text-foreground",
                  )}
                >
                  {figure.count === undefined ? " " : <CompactCount n={figure.count} />}
                </span>
                {figure.change && <span className="text-xs text-muted tabular-nums">{figure.change}</span>}
              </span>
              <span className="mt-0.5 block truncate text-xs text-muted">{figure.label}</span>
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}
