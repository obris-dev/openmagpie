"use client";

import { ChevronLeftIcon, ChevronRightIcon } from "@heroicons/react/20/solid";
import { DayPicker, type DateRange } from "react-day-picker";
import { cn } from "./cn";

export type { DateRange };

// The day's button carries the look (the cell is only its range band), so a
// part's look is set on its button from the cell's modifier class.
const SELECTED_END = "[&>button]:bg-signal [&>button]:font-semibold [&>button]:text-paper [&>button]:hover:bg-signal";

/** A month calendar for picking a range of days: react-day-picker, unstyled,
 * on the theme's roles (DESIGN.md, "Time range"). Its grid, range selection,
 * keyboard (arrows, Page Up / Down for months) and labels for a screen reader
 * are the library's; days after `latest` or before `earliest` can't be picked. */
export function RangeCalendar({
  selected,
  onSelect,
  latest,
  earliest,
  weekStartsOn,
  className,
}: {
  selected: DateRange | undefined;
  onSelect: (range: DateRange | undefined) => void;
  /** The last day that can be picked (today, for a range of what happened). */
  latest?: Date;
  /** The first day that can be picked (how far back a range can reach). */
  earliest?: Date;
  /** The first day of the reader's week (Sunday 0), so the grid's columns
   * match where "This week" starts. */
  weekStartsOn?: 0 | 1 | 2 | 3 | 4 | 5 | 6;
  className?: string;
}) {
  return (
    <DayPicker
      mode="range"
      selected={selected}
      onSelect={onSelect}
      disabled={[...(latest ? [{ after: latest }] : []), ...(earliest ? [{ before: earliest }] : [])]}
      startMonth={earliest}
      endMonth={latest}
      defaultMonth={selected?.to ?? selected?.from ?? latest}
      navLayout="around"
      weekStartsOn={weekStartsOn}
      className={className}
      classNames={{
        root: "w-full",
        months: "relative",
        month: "grid grid-cols-[2rem_1fr_2rem] items-center gap-y-2",
        month_caption: "col-start-2 row-start-1 flex h-8 items-center justify-center",
        caption_label: "text-sm font-semibold text-foreground",
        button_previous:
          "col-start-1 row-start-1 inline-flex size-8 cursor-pointer items-center justify-center rounded-sm text-muted hover:bg-wash disabled:pointer-events-none disabled:opacity-40",
        button_next:
          "col-start-3 row-start-1 inline-flex size-8 cursor-pointer items-center justify-center rounded-sm text-muted hover:bg-wash disabled:pointer-events-none disabled:opacity-40",
        month_grid: "col-span-3 w-full border-collapse",
        weekdays: "",
        weekday: "h-8 text-xs font-normal text-muted",
        week: "",
        day: "p-0 text-center text-sm",
        day_button:
          "mx-auto inline-flex size-9 cursor-pointer items-center justify-center rounded-sm text-foreground hover:bg-wash max-sm:size-11",
        today: "[&>button]:ring-1 [&>button]:ring-inset [&>button]:ring-edge",
        range_middle: "bg-signal/12 [&>button]:rounded-none [&>button]:hover:bg-signal/20",
        range_start: cn(SELECTED_END, "rounded-l-sm bg-signal/12"),
        range_end: cn(SELECTED_END, "rounded-r-sm bg-signal/12"),
        selected: "",
        disabled: "[&>button]:pointer-events-none [&>button]:text-faint",
        outside: "invisible",
        hidden: "invisible",
      }}
      components={{
        Chevron: ({ orientation }) =>
          orientation === "left" ? (
            <ChevronLeftIcon aria-hidden className="size-4" />
          ) : (
            <ChevronRightIcon aria-hidden className="size-4" />
          ),
      }}
    />
  );
}
