"use client";

import { useId, useState } from "react";
import { CalendarIcon, ChevronDownIcon } from "@heroicons/react/16/solid";
import {
  Button,
  Popover,
  PopoverButton,
  PopoverPanel,
  RangeCalendar,
  buttonClasses,
  cn,
  FormActions,
  FormField,
  Input,
  Select,
  type DateRange,
} from "@magpie/ui";

import { startOfDay, weekStartDay } from "@/app/_lib/local-time";
import { HEADER_BUTTON_CLASS } from "../../_components/page-header";
import { useRange } from "../_lib/use-range";
import {
  AGO_UNIT,
  DRAFT,
  MAX_RANGE_DAYS,
  RANGE_PRESETS,
  agoUnitWord,
  describeRange,
  pickedRange,
  presetLabel,
  draftOf,
  presetOf,
  presetQuery,
  type AgoUnit,
  type Draft,
  type RangeQuery,
} from "../_lib/range";

/** The exact range under a page's title, when the picker's label leaves its
 * times out ("Dec 1, 10:00 AM to Dec 7, 6:00 PM"); nothing otherwise. */
export function RangeExact() {
  const { text } = useRange();
  return text.exact ? <span>{text.exact}</span> : null;
}

/** A watch page's time range (DESIGN.md, "Time range"): a header button
 * naming the range, opening one popover with the presets (each applies at
 * once), a "Last N minutes / hours / days" row and a calendar of days with
 * optional times (applied with Apply). */
export function RangePicker({ clears = [] }: { clears?: readonly string[] }) {
  const { text, query, apply } = useRange(clears);
  return (
    <Popover className="relative">
      <PopoverButton
        // Says what the control is, and is named before hydration too, when
        // an exact range's label waits.
        aria-label={text.label ? `Time range: ${text.label}` : "Time range"}
        className={buttonClasses({ variant: "outline", size: "sm" }, cn(HEADER_BUTTON_CLASS, "max-w-60 gap-2"))}
      >
        <CalendarIcon aria-hidden className="size-4 shrink-0 text-muted" />
        <span className="truncate">{text.label}</span>
        <ChevronDownIcon aria-hidden className="size-4 shrink-0 text-muted" />
      </PopoverButton>
      <PopoverPanel className="w-[min(38rem,calc(100vw-2rem))]">
        {({ close }) => (
          <RangePanel
            current={query}
            onApply={(next) => {
              apply(next);
              close();
            }}
            onCancel={() => close()}
          />
        )}
      </PopoverPanel>
    </Popover>
  );
}

/** The popover's content, mounted each time it opens, so it starts from the
 * range the page shows. */
function RangePanel({
  current,
  onApply,
  onCancel,
}: {
  current: RangeQuery;
  onApply: (next: RangeQuery) => void;
  onCancel: () => void;
}) {
  const id = useId();
  const [now] = useState(() => new Date());
  const shownPreset = presetOf(current, now);
  const [start] = useState(() => draftOf(current, now));
  const [draft, setDraft] = useState<Draft | null>(start.draft);
  const [amount, setAmount] = useState(start.fields.amount);
  const [unit, setUnit] = useState<AgoUnit>(start.fields.unit);
  const [days, setDays] = useState<DateRange | undefined>(start.fields.days);
  const [startTime, setStartTime] = useState(start.fields.startTime);
  const [endTime, setEndTime] = useState(start.fields.endTime);

  const picked = pickedRange(draft, { amount, unit, days, startTime, endTime }, now);
  const said = picked.problem ?? (picked.query ? describeAt(picked.query, now) : null);

  return (
    <div className="text-sm">
      <div className="flex flex-col sm:flex-row">
        <div
          role="group"
          aria-label="Presets"
          className="flex flex-col gap-px border-b border-hairline p-2 sm:w-60 sm:shrink-0 sm:border-r sm:border-b-0"
        >
          {RANGE_PRESETS.map((preset) => (
            <button
              key={preset}
              type="button"
              aria-pressed={draft === null && shownPreset === preset}
              onClick={() => onApply(presetQuery(preset, new Date()))}
              className={cn(
                "flex min-h-8 items-center justify-between rounded-sm px-2 text-left text-foreground hover:bg-wash max-sm:min-h-11",
                draft === null && shownPreset === preset && "bg-wash font-medium",
              )}
            >
              {presetLabel(preset)}
            </button>
          ))}
          <div aria-hidden className="mx-1 my-1.5 h-px bg-hairline" />
          <div className={cn("flex items-center gap-1.5 rounded-sm px-2 py-1", draft === DRAFT.AGO && "bg-wash")}>
            <label htmlFor={`${id}-amount`}>Last</label>
            <Input
              id={`${id}-amount`}
              type="number"
              inputMode="numeric"
              min={1}
              value={amount}
              onChange={(event) => {
                setAmount(event.target.value);
                setDraft(DRAFT.AGO);
              }}
              className="w-14 shrink-0 px-2"
            />
            <Select
              label="Unit"
              value={unit}
              onChange={(next) => {
                setUnit(next);
                setDraft(DRAFT.AGO);
              }}
              options={Object.values(AGO_UNIT).map((option) => ({ value: option, label: agoUnitWord(option) }))}
              className="min-w-0 flex-1"
            />
          </div>
        </div>
        <div className="flex min-w-0 flex-1 flex-col gap-3 p-3">
          <RangeCalendar
            selected={days}
            latest={now}
            weekStartsOn={weekStartDay() as 0 | 1 | 2 | 3 | 4 | 5 | 6}
            // A day whose start is within reach (the reach is counted from now).
            earliest={startOfDay(MAX_RANGE_DAYS - 1, now)}
            onSelect={(range) => {
              setDays(range);
              setDraft(DRAFT.DATES);
            }}
          />
          <div className="grid grid-cols-2 gap-3">
            <FormField label="Start time" htmlFor={`${id}-start`}>
              <Input
                id={`${id}-start`}
                type="time"
                value={startTime}
                onChange={(event) => {
                  setStartTime(event.target.value);
                  setDraft(DRAFT.DATES);
                }}
              />
            </FormField>
            <FormField label="End time" htmlFor={`${id}-end`}>
              <Input
                id={`${id}-end`}
                type="time"
                value={endTime}
                onChange={(event) => {
                  setEndTime(event.target.value);
                  setDraft(DRAFT.DATES);
                }}
              />
            </FormField>
          </div>
        </div>
      </div>
      <FormActions
        className="border-t border-hairline px-3 py-2.5"
        // The note's own line is read out as it changes; with nothing to say there's no line.
        note={said && <p className={picked.problem ? "text-danger" : "text-muted"}>{said}</p>}
      >
        <Button variant="outline" size="sm" onClick={onCancel}>
          Cancel
        </Button>
        <Button size="sm" disabled={!picked.query} onClick={() => picked.query && onApply(picked.query)}>
          Apply
        </Button>
      </FormActions>
    </div>
  );
}

/** How a picked range reads in the popover's footer: the exact times when
 * the short label leaves them out. */
function describeAt(query: RangeQuery, now: Date): string {
  const text = describeRange(query, now);
  return text.exact ?? text.label;
}
