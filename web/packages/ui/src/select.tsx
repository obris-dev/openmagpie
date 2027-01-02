"use client";

import { Field, Label, Listbox, ListboxButton, ListboxOption, ListboxOptions } from "@headlessui/react";
import { CheckIcon, ChevronDownIcon, ChevronUpDownIcon } from "@heroicons/react/20/solid";

import type { ComponentType } from "react";

import { cn } from "./cn";
import { fieldClasses } from "./input";

export interface SelectOption<T extends string | number> {
  value: T;
  label: string;
  disabled?: boolean;
  /** Shown at the end of its row, quieter (a saved webhook's host). */
  aside?: string;
  /** A line under the label, for a choice that needs telling apart. */
  description?: string;
  /** Starts a new group: a line above it. */
  divided?: boolean;
  /** Before the label, quieter (an outbound arrow for a choice that opens a
   * new tab). */
  icon?: ComponentType<{ className?: string; "aria-hidden"?: boolean }>;
}

export interface SelectProps<T extends string | number> {
  value: T | null;
  onChange: (value: T) => void;
  options: readonly SelectOption<T>[];
  /** Shown when `value` matches no option (e.g. "Add it as…"). */
  placeholder?: string;
  id?: string;
  invalid?: boolean;
  disabled?: boolean;
  className?: string;
  /** What's being chosen ("Unit", "Resync from"): the button is named this
   * plus its value ("Unit minutes"), so a screen reader hears both. Pass it
   * even inside a `FormField`, which shows its own label. */
  label: string;
  /** Focused when a drawer or dialog opens (its `data-autofocus`), as the
   * first field of a new form. */
  autoFocus?: boolean;
  /** `field` (default) is the boxed form control; `inline` is quiet text
   * with a chevron, for a choice inside a row or a heading, where a box
   * would outweigh what it's about. */
  variant?: "field" | "inline";
  /** The id of a line about the choice (a field's hint or error, the reason
   * it's off), read with the button. */
  describedBy?: string;
}

/** A pick-one field in the field look, on Headless UI's Listbox: the menu is
 * anchored to the button and floats above everything (dialogs, tables,
 * scroll containers), with keyboard navigation and focus return built in.
 * `id` goes on the button, so a `FormField` label points at it. Named
 * through Headless UI's own Field and Label (a hidden one): Headless sets the
 * button's `aria-labelledby` itself, to its Labels plus the button, so a
 * name set any other way would lose the value. */
export function Select<T extends string | number>({
  value,
  onChange,
  options,
  placeholder = "Choose…",
  id,
  invalid,
  disabled,
  className,
  label,
  autoFocus,
  variant = "field",
  describedBy,
}: SelectProps<T>) {
  const selected = options.find((option) => option.value === value);
  const inline = variant === "inline";
  return (
    // `contents`: the Field only carries the label's id to the button.
    <Field as="span" className="contents" disabled={disabled}>
      <Label className="sr-only">{label}</Label>
      {/* Null (nothing chosen yet) stays controlled; Headless UI types it as T. */}
      <Listbox value={value as T} onChange={onChange} disabled={disabled}>
        <ListboxButton
          id={id}
          data-autofocus={autoFocus || undefined}
          aria-invalid={invalid || undefined}
          aria-describedby={describedBy}
          className={
            inline
              ? cn(
                  "inline-flex cursor-pointer items-center gap-0.5 rounded-sm px-1.5 py-0.5 whitespace-nowrap hover:bg-wash data-open:bg-wash data-disabled:cursor-default",
                  className,
                )
              : fieldClasses(invalid, cn("relative cursor-pointer pr-10 text-left data-disabled:cursor-default", className))
          }
        >
          <span className={cn("block truncate", !selected && !inline && "text-faint")}>
            {selected?.label ?? placeholder}
          </span>
          {inline ? (
            <ChevronDownIcon aria-hidden className="pointer-events-none size-4 shrink-0 opacity-70" />
          ) : (
            <ChevronUpDownIcon
              aria-hidden
              className="pointer-events-none absolute inset-y-0 right-3 my-auto size-4 text-muted"
            />
          )}
        </ListboxButton>
        <ListboxOptions
          anchor={inline ? "bottom end" : "bottom start"}
          transition
          className={cn(
            // At least as wide as the button, wider when a label needs it.
            "z-50 w-max min-w-(--button-width) max-w-[min(24rem,calc(100vw-1.5rem))] rounded-lg border border-hairline bg-surface py-1 shadow-lg outline-none",
            "[--anchor-gap:0.25rem] [--anchor-padding:0.75rem] transition duration-100 ease-out data-closed:opacity-0",
            "sm:text-sm",
          )}
        >
          {options.map((option) => (
            <ListboxOption
              key={String(option.value)}
              value={option.value}
              disabled={option.disabled}
              className={cn(
                "group relative cursor-pointer py-2 pr-9 pl-3 text-foreground select-none data-disabled:cursor-default data-disabled:opacity-40 data-focus:bg-wash",
                option.divided && "mt-1 border-t border-hairline pt-3",
              )}
            >
              <span className="flex items-baseline justify-between gap-3">
                <span className="flex min-w-0 items-center gap-1.5">
                  {option.icon && <option.icon aria-hidden className="size-3.5 shrink-0 text-muted" />}
                  <span className="block truncate group-data-selected:font-medium">{option.label}</span>
                </span>
                {option.aside && <span className="shrink-0 font-mono text-[13px] text-muted">{option.aside}</span>}
              </span>
              {option.description && <span className="block text-xs text-muted">{option.description}</span>}
              <CheckIcon
                aria-hidden
                className="invisible absolute inset-y-0 right-3 my-auto size-4 text-signal group-data-selected:visible"
              />
            </ListboxOption>
          ))}
        </ListboxOptions>
      </Listbox>
    </Field>
  );
}
