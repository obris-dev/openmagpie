"use client";

import { useId, useState } from "react";
import { MetaLine, cn, formatCount } from "@magpie/ui";

import { ABOVE_ROW_LINK } from "@/app/_lib/row-link";
import { ClampedText } from "../../_components/clamped-text";
import type { NamedItem, NamedValue } from "../_lib/steps";

/** How many named items show before "Show all" (Details' lists, a run
 * drawer's values), and how many of a run's values before "+N more" (a run
 * row, one line). */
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

/** "Show all N" / "Show fewer" under a list cut at ITEMS_SHOWN, in place:
 * named for a screen reader by what it opens ("Show all 12 of What it sent",
 * the words after the count unseen) and pointing at the list it opens. */
function ShowAllToggle({
  open,
  total,
  label,
  controls,
  onToggle,
}: {
  open: boolean;
  total: number;
  label: string;
  controls: string;
  onToggle: () => void;
}) {
  return (
    <button type="button" aria-expanded={open} aria-controls={controls} onClick={onToggle} className={TOGGLE_CLASS}>
      {open ? "Show fewer" : `Show all ${formatCount(total)}`}
      <span className="sr-only"> of {label}</span>
    </button>
  );
}

/** A setting that is a list (extract's fields), for Details: each name with
 * its line under it, the first few shown and the rest a click away in place
 * (DESIGN.md: never a scroll box inside the page). */
export function NamedItemList({ items, label }: { items: NamedItem[]; label: string }) {
  const [open, setOpen] = useState(false);
  const listId = useId();
  const shown = open ? items : items.slice(0, ITEMS_SHOWN);
  return (
    <div className="space-y-2">
      {/* Each name as the chip the watch page shows it as, its line under it,
          a hairline between: set apart from Details' own label / value pairs. */}
      <ul id={listId} className="divide-y divide-hairline">
        {shown.map((item) => (
          <li key={item.name} className="space-y-1 py-2 first:pt-0.5">
            <span className={CHIP}>{item.name}</span>
            <p className="line-clamp-2 text-xs text-muted">{item.detail}</p>
          </li>
        ))}
      </ul>
      {items.length > ITEMS_SHOWN && (
        <ShowAllToggle open={open} total={items.length} label={label} controls={listId} onToggle={() => setOpen(!open)} />
      )}
    </div>
  );
}

/** Named values in a run's drawer (extract's every field it looked for; what a
 * delivery sent): each name beside its value, a missing one said faintly in
 * `missing`'s words ("not found" for extract, "empty" for a field sent with
 * nothing), a long value cut at four lines with "Show more", the first few
 * shown and the rest a click away in place (the same toggle as Details'
 * lists). */
export function NamedValueList({
  values,
  label,
  missing = "not found",
}: {
  values: NamedValue[];
  label: string;
  missing?: string;
}) {
  const [open, setOpen] = useState(false);
  const listId = useId();
  const shown = open ? values : values.slice(0, ITEMS_SHOWN);
  return (
    <div className="space-y-2">
      <dl id={listId} className="divide-y divide-hairline text-sm">
        {shown.map((field) => (
          <div key={field.name} className="flex gap-4 py-2 first:pt-0">
            <dt className="w-32 shrink-0 text-muted [overflow-wrap:anywhere]">{field.name}</dt>
            <dd className="min-w-0 flex-1 text-foreground">
              {field.value === null ? <span className="text-faint">{missing}</span> : <ClampedText text={field.value} label={field.name} />}
            </dd>
          </div>
        ))}
      </dl>
      {values.length > ITEMS_SHOWN && (
        <ShowAllToggle open={open} total={values.length} label={label} controls={listId} onToggle={() => setOpen(!open)} />
      )}
    </div>
  );
}

/** A run's named values (what extract found: the fields it looked for, in
 * the step's order where they overlap, then any the step since dropped): each
 * name muted and its value in full color, a long value cut short (more in
 * the run's drawer: the row's link covers a hover), one not found said
 * faintly. Past a few: how many were found up front, and "+N more" to show
 * them all, in place. `label` (the post's title) names that button for a
 * screen reader, so each row's isn't the same "+3 more". */
export function RunValues({ values, label }: { values: NamedValue[]; label?: string }) {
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
                    {label && <span className="sr-only"> of {label}</span>}
                  </button>
                ),
              },
            ]
          : []),
      ]}
    />
  );
}
