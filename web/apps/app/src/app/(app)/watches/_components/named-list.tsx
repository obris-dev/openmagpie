"use client";

import { useState } from "react";
import { MetaLine, cn } from "@magpie/ui";

import { ABOVE_ROW_LINK } from "@/app/_lib/row-link";
import type { NamedItem, NamedValue } from "../_lib/steps";

/** How many named items show before "Show all" (Details), and how many of a
 * run's values before "+N more" (a run row). */
const ITEMS_SHOWN = 5;
const VALUES_SHOWN = 4;

/** A field's name as a chip: the watch page's step body, Details' lists. */
const CHIP = "inline-block rounded-sm border border-hairline px-2 text-xs leading-5 text-foreground [overflow-wrap:anywhere]";

/** Names as chips, wrapping (extract's fields on the watch page, the fields
 * a delivery sends in Details). */
export function Chips({ items }: { items: string[] }) {
  return (
    <ul className="flex flex-wrap gap-1.5">
      {items.map((item) => (
        <li key={item} className={CHIP}>
          {item}
        </li>
      ))}
    </ul>
  );
}

// Above a row's stretched link (a run's row opens its drawer), so it stays clickable.
const TOGGLE_CLASS = cn(ABOVE_ROW_LINK, "text-accent hover:underline");

/** A setting that is a list (extract's fields), for Details: each name with
 * its line under it, the first few shown and the rest a click away in place
 * (DESIGN.md: never a scroll box inside the page). */
export function NamedItemList({ items }: { items: NamedItem[] }) {
  const [open, setOpen] = useState(false);
  const shown = open ? items : items.slice(0, ITEMS_SHOWN);
  return (
    <div className="space-y-2">
      {/* Each name as the chip the watch page shows it as, its line under it,
          a hairline between: set apart from Details' own label / value pairs. */}
      <ul className="divide-y divide-hairline">
        {shown.map((item) => (
          <li key={item.name} className="space-y-1 py-2 first:pt-0.5">
            <span className={CHIP}>{item.name}</span>
            <p className="line-clamp-2 text-xs text-muted">{item.detail}</p>
          </li>
        ))}
      </ul>
      {items.length > ITEMS_SHOWN && (
        <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className={TOGGLE_CLASS}>
          {open ? "Show fewer" : `Show all ${items.length}`}
        </button>
      )}
    </div>
  );
}

/** A run's named values (what extract found), in the step's order: each
 * name muted and its value in full color, a long value cut short (whole in
 * the run's drawer: the row's link covers a hover), one not found said
 * faintly. Past a few: how many were found up
 * front, and "+N more" to show them all, in place. */
export function RunValues({ values }: { values: NamedValue[] }) {
  const [open, setOpen] = useState(false);
  const many = values.length > VALUES_SHOWN;
  const shown = open ? values : values.slice(0, VALUES_SHOWN);
  const found = values.filter((field) => field.value !== null).length;
  return (
    <MetaLine
      className="mt-1 text-sm"
      items={[
        ...(many ? [{ key: "#found", content: <span className="text-muted">{`${found} of ${values.length} found`}</span> }] : []),
        ...shown.map((field) => ({
          key: `field:${field.name}`,
          content: (
            <span>
              <span className="text-muted">{field.name}</span>{" "}
              {field.value === null ? (
                <span className="text-faint">not found</span>
              ) : (
                <span
                  title={field.value}
                  className={
                    open
                      ? "text-foreground [overflow-wrap:anywhere]"
                      : "inline-block max-w-[24ch] truncate align-bottom text-foreground"
                  }
                >
                  {field.value}
                </span>
              )}
            </span>
          ),
        })),
        ...(many
          ? [
              {
                key: "#more",
                content: (
                  <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className={TOGGLE_CLASS}>
                    {open ? "Show fewer" : `+${values.length - VALUES_SHOWN} more`}
                  </button>
                ),
              },
            ]
          : []),
      ]}
    />
  );
}
