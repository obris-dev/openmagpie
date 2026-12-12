"use client";

import { useEffect, type ReactNode } from "react";
import { Combobox, ComboboxInput, ComboboxOption, ComboboxOptions } from "@headlessui/react";
import { MagnifyingGlassIcon, PlusIcon } from "@heroicons/react/16/solid";

import { buttonClasses, type ButtonVariant } from "./button";
import { fieldClasses } from "./input";
import { Popover, PopoverButton, PopoverPanel } from "./popover";
import type { ComboboxChoice } from "./combobox";

/** Tells its caller the menu opened, and closed again when it unmounts (the
 * panel's content only exists while open). */
function Opened({ onOpenChange }: { onOpenChange?: (open: boolean) => void }) {
  useEffect(() => {
    onOpenChange?.(true);
    return () => onOpenChange?.(false);
  }, [onOpenChange]);
  return null;
}

/** "+ Add a …" for adding one of many (a feed to a watch): a button that opens
 * a menu with a search field, focused, over the matching choices (DESIGN.md,
 * "Forms and drawers"). Picking one hands it over and closes the menu; the
 * caller keeps the query (to search the server as it changes, and only while
 * open: `onOpenChange`) and leaves out what's already added. `noMatch` is the
 * line shown when there are no choices (searching, nothing found, ...). */
export function SearchMenu<T>({
  id,
  label,
  query,
  onQueryChange,
  choices,
  onPick,
  placeholder,
  noMatch,
  variant = "outline",
  disabled = false,
  onOpenChange,
}: {
  /** The button's id, for a form's label (pressing the label opens the
   * menu; the button keeps its own words as its name). */
  id?: string;
  /** The button's words ("Add a feed"), also the search field's name. */
  label: string;
  query: string;
  onQueryChange: (query: string) => void;
  choices: ComboboxChoice<T>[];
  onPick: (value: T) => void;
  placeholder?: string;
  /** What the menu says when nothing matches ("No feeds match"). */
  noMatch: ReactNode;
  variant?: ButtonVariant;
  /** Off while the last pick is still saving, so a pick can't overtake it. */
  disabled?: boolean;
  /** Called with true as the menu opens and false as it closes; pass a stable
   * function (a state setter). */
  onOpenChange?: (open: boolean) => void;
}) {
  return (
    <Popover className="relative">
      <PopoverButton id={id} aria-label={label} disabled={disabled} className={buttonClasses({ variant, size: "sm" }, "gap-1.5")}>
        <PlusIcon aria-hidden className="size-4" />
        {label}
      </PopoverButton>
      <PopoverPanel anchor="bottom start" className="w-[min(22rem,calc(100vw-2rem))] p-2">
        {({ close }) => (
          <>
          <Opened onOpenChange={onOpenChange} />
          <Combobox<T | null>
            value={null}
            onChange={(value) => {
              if (value === null) return;
              onPick(value);
              onQueryChange("");
              close();
            }}
          >
            <div className="relative">
              <span aria-hidden className="pointer-events-none absolute inset-y-0 left-3 my-auto flex size-4 items-center text-muted">
                <MagnifyingGlassIcon className="size-4" />
              </span>
              <ComboboxInput
                aria-label={label}
                placeholder={placeholder}
                autoComplete="off"
                autoFocus
                value={query}
                onChange={(event) => onQueryChange(event.target.value)}
                className={fieldClasses(false, "pl-9")}
              />
            </div>
            {choices.length > 0 ? (
              <ComboboxOptions static className="mt-1 max-h-72 overflow-y-auto outline-none sm:text-sm">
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
            ) : (
              <p className="px-3 py-2 text-sm text-muted">{noMatch}</p>
            )}
          </Combobox>
          </>
        )}
      </PopoverPanel>
    </Popover>
  );
}
