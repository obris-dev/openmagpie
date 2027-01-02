"use client";

import { Fragment, useEffect, useId, type ReactNode } from "react";
import { Combobox, ComboboxInput, ComboboxOption, ComboboxOptions } from "@headlessui/react";
import { MagnifyingGlassIcon, PlusIcon } from "@heroicons/react/16/solid";

import { buttonClasses, type ButtonVariant } from "./button";
import { cn } from "./cn";
import { fieldClasses } from "./input";
import { Popover, PopoverButton, PopoverPanel } from "./popover";
import type { ComboboxChoice } from "./combobox";
import { matchRuns } from "./search-groups";

/** A menu choice; `group` is the heading it's listed under, shown once above
 * the first choice of each group ("The post", "Step 1: Extract"), so give a
 * grouped menu its choices group by group (`searchGroups` narrows them). */
export type SearchMenuChoice<T> = ComboboxChoice<T> & {
  group?: string;
  groupContent?: ReactNode;
  /** Shown but not pickable (a model on an LLM that can't be reached). */
  disabled?: boolean;
};

/** `text` with the words of `query` that it holds in bold, for showing what a
 * search matched. */
export function Highlight({ text, query }: { text: string; query: string }) {
  return (
    <>
      {matchRuns(text, query).map((run, index) =>
        run.match ? (
          <b key={index} className="font-semibold text-foreground">
            {run.text}
          </b>
        ) : (
          <Fragment key={index}>{run.text}</Fragment>
        ),
      )}
    </>
  );
}

/** `choices` cut into runs of one group each, in order (an ungrouped run
 * has no `group`). */
function runs<T>(choices: SearchMenuChoice<T>[]): { group?: string; choices: SearchMenuChoice<T>[] }[] {
  const out: { group?: string; choices: SearchMenuChoice<T>[] }[] = [];
  for (const choice of choices) {
    const last = out.at(-1);
    if (last && last.group === choice.group) last.choices.push(choice);
    else out.push({ group: choice.group, choices: [choice] });
  }
  return out;
}

/** What a menu option takes: one choice, or a group's action (`groupActions`). */
const PICKED = { ONE: "one", GROUP: "group" } as const;
type Picked<T> = { kind: typeof PICKED.ONE; value: T } | { kind: typeof PICKED.GROUP; group: string; shown: T[] };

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
  buttonClassName,
  onOpenChange,
  groupActions,
  buttonContent,
  invalid = false,
  describedBy,
}: {
  /** The button's id, for a form's label (pressing the label opens the
   * menu; the button is named by `label`). */
  id?: string;
  /** The button's words ("Add a feed"), also the search field's name. */
  label: string;
  query: string;
  onQueryChange: (query: string) => void;
  choices: SearchMenuChoice<T>[];
  onPick: (value: T) => void;
  placeholder?: string;
  /** What the menu says when nothing matches ("No feeds match"). */
  noMatch: ReactNode;
  variant?: ButtonVariant;
  /** The button's look in place of a `variant` button's (a list's last row,
   * "+ Add a field"). */
  buttonClassName?: string;
  /** Called with true as the menu opens and false as it closes; pass a stable
   * function (a state setter). */
  onOpenChange?: (open: boolean) => void;
  /** One action for a group, by its `group` ("Add all 3 columns"): the group's
   * last option (a search's top match stays what Enter picks), so the arrow
   * keys, Enter and Tab reach it as any choice.
   * Taking it hands over the group's choices as shown (what the search left)
   * and closes the menu, as a pick does. Shown only while the group has
   * choices. */
  groupActions?: Partial<Record<string, { label: string; onSelect: (shown: T[]) => void }>>;
  /** What the button shows in place of "+" and `label` (a row's picker
   * showing what it holds: "title" over "The post"). Its name is then `label`
   * followed by what it shows, so the value is read out too. */
  buttonContent?: ReactNode;
  /** A picker whose value is wrong or missing (its error under it). */
  invalid?: boolean;
  /** The id of what describes it (its error), read with its name. */
  describedBy?: string;
}) {
  const menuId = useId();
  return (
    <Popover className="relative">
      <PopoverButton
        id={id}
        // With content of its own, the label is said first, then the content
        // (its visible words stay in its name); without, the label is all of it.
        aria-label={buttonContent ? undefined : label}
        aria-invalid={invalid || undefined}
        aria-describedby={describedBy}
        className={buttonClassName ?? buttonClasses({ variant, size: "sm" }, "gap-1.5")}
      >
        {buttonContent ? (
          <>
            <span className="sr-only">{label}: </span>
            {buttonContent}
          </>
        ) : (
          <>
            <PlusIcon aria-hidden className="size-4" />
            {label}
          </>
        )}
      </PopoverButton>
      {/* As wide as its button (a picker drawn as a field), never under
          22rem (a "+ Add" button's menu), at most 40rem and the screen. */}
      <PopoverPanel
        anchor="bottom start"
        className="w-[min(max(22rem,var(--button-width)),40rem,calc(100vw-2rem))] p-2"
      >
        {({ close }) => (
          <>
          <Opened onOpenChange={onOpenChange} />
          <Combobox<Picked<T> | null>
            value={null}
            onChange={(picked) => {
              if (picked === null) return;
              if (picked.kind === PICKED.GROUP) groupActions?.[picked.group]?.onSelect(picked.shown);
              else onPick(picked.value);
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
                {runs(choices).map((run, index) => {
                  const options = run.choices.map((choice) => (
                    <ComboboxOption
                      key={choice.key}
                      value={{ kind: PICKED.ONE, value: choice.value }}
                      disabled={choice.disabled}
                      className="cursor-pointer px-3 py-2 text-foreground select-none data-disabled:cursor-default data-disabled:opacity-40 data-focus:bg-wash"
                    >
                      {choice.content}
                    </ComboboxOption>
                  ));
                  if (run.group === undefined) return <Fragment key={`run-${index}`}>{options}</Fragment>;
                  // A heading names its options for a screen reader too, so
                  // two "company" read as from different steps.
                  const headingId = `${menuId}-group-${index}`;
                  const action = groupActions?.[run.group];
                  return (
                    <div key={`run-${index}`} role="group" aria-labelledby={headingId}>
                      <div
                        id={headingId}
                        className={cn("px-3 pt-2 pb-1 text-xs text-muted select-none", index > 0 && "mt-1 border-t border-hairline")}
                      >
                        {run.choices[0]?.groupContent ?? run.group}
                      </div>
                      {options}
                      {/* Last, so a search's top match stays what Enter picks. */}
                      {action && (
                        <ComboboxOption
                          value={{ kind: PICKED.GROUP, group: run.group, shown: run.choices.map((choice) => choice.value) }}
                          className="cursor-pointer px-3 py-2 font-medium text-accent select-none data-focus:bg-wash"
                        >
                          {action.label}
                        </ComboboxOption>
                      )}
                    </div>
                  );
                })}
              </ComboboxOptions>
            ) : (
              // As far from the search as the first option, and as far from
              // the panel's foot as the search is from its top.
              <p className="mt-1 px-3 pt-2 pb-1 text-sm text-muted">{noMatch}</p>
            )}
          </Combobox>
          </>
        )}
      </PopoverPanel>
    </Popover>
  );
}
