"use client";

import type { ReactNode } from "react";
import { Combobox as HeadlessCombobox, ComboboxInput, ComboboxOption, ComboboxOptions } from "@headlessui/react";

import { cn } from "./cn";
import { fieldClasses } from "./input";

export interface ComboboxChoice<T> {
  key: string;
  value: T;
  content: ReactNode;
}

/** A standing text field whose list opens on focus and narrows as you type,
 * where typing is the field itself (not for holding a value: picking runs
 * `onPick` and the field stays as typed, usually cleared by the caller); to
 * add one of many from a button, `SearchMenu`. The list floats over
 * dialogs and tables, with keyboard navigation (Headless UI's Combobox). */
export function Combobox<T>({
  query,
  onQueryChange,
  choices,
  onPick,
  placeholder,
  icon,
  className,
  "aria-label": ariaLabel,
}: {
  query: string;
  onQueryChange: (query: string) => void;
  choices: ComboboxChoice<T>[];
  onPick: (value: T) => void;
  placeholder?: string;
  /** A small icon inside the field, on the left. */
  icon?: ReactNode;
  className?: string;
  "aria-label": string;
}) {
  return (
    <HeadlessCombobox<T | null> value={null} onChange={(value) => value !== null && onPick(value)} immediate>
      <div className={cn("relative", className)}>
        {icon && (
          <span aria-hidden className="pointer-events-none absolute inset-y-0 left-3 my-auto flex size-4 items-center text-muted">
            {icon}
          </span>
        )}
        <ComboboxInput
          aria-label={ariaLabel}
          placeholder={placeholder}
          autoComplete="off"
          value={query}
          onChange={(event) => onQueryChange(event.target.value)}
          className={fieldClasses(false, icon ? "pl-9" : undefined)}
        />
      </div>
      {choices.length > 0 && (
        <ComboboxOptions
          anchor="bottom start"
          className="z-50 w-(--input-width) max-w-[calc(100vw-1.5rem)] rounded-lg border border-hairline bg-surface py-1 shadow-lg outline-none [--anchor-gap:0.25rem] sm:text-sm"
        >
          {choices.map((choice) => (
            <ComboboxOption
              key={choice.key}
              value={choice.value}
              className="cursor-default px-3 py-2 text-foreground select-none data-focus:bg-wash"
            >
              {choice.content}
            </ComboboxOption>
          ))}
        </ComboboxOptions>
      )}
    </HeadlessCombobox>
  );
}
