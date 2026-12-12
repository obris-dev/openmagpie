"use client";

import type { ReactNode } from "react";
import { Combobox, ComboboxInput, ComboboxOption, ComboboxOptions } from "@headlessui/react";
import { MagnifyingGlassIcon, PlusIcon } from "@heroicons/react/16/solid";

import { buttonClasses, type ButtonVariant } from "./button";
import { cn } from "./cn";
import { fieldClasses } from "./input";
import { Popover, PopoverButton, PopoverPanel } from "./popover";
import type { ComboboxChoice } from "./combobox";

/** "+ Add a …" for adding one of many (a feed to a watch): a button that opens
 * a menu with a search field, focused, over the matching choices (DESIGN.md,
 * "Forms and drawers"). Picking one hands it over and closes the menu; the
 * caller keeps the query (to search the server as it changes) and leaves out
 * what's already added. */
export function SearchMenu<T>({
  label,
  query,
  onQueryChange,
  choices,
  onPick,
  placeholder,
  noMatch,
  variant = "outline",
}: {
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
}) {
  return (
    <Popover className="relative">
      <PopoverButton className={buttonClasses({ variant, size: "sm" }, "gap-1.5")}>
        <PlusIcon aria-hidden className="size-4" />
        {label}
      </PopoverButton>
      <PopoverPanel anchor="bottom start" className="w-[min(22rem,calc(100vw-2rem))] p-2">
        {({ close }) => (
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
                    className={cn("cursor-default rounded-md px-3 py-2 text-foreground select-none data-focus:bg-wash")}
                  >
                    {choice.content}
                  </ComboboxOption>
                ))}
              </ComboboxOptions>
            ) : (
              <p className="px-3 py-2 text-sm text-muted">{noMatch}</p>
            )}
          </Combobox>
        )}
      </PopoverPanel>
    </Popover>
  );
}
