"use client";

import { forwardRef, useState, type InputHTMLAttributes } from "react";
import { Field, Label, Listbox, ListboxButton, ListboxOption, ListboxOptions } from "@headlessui/react";
import { CheckIcon, ChevronDownIcon } from "@heroicons/react/16/solid";

import { cn } from "./cn";
import { URL_SCHEMES, joinUrl, schemeOf, splitUrl, type UrlScheme } from "./url-scheme";

export interface UrlInputProps extends Omit<InputHTMLAttributes<HTMLInputElement>, "value" | "onChange" | "type"> {
  /** The whole URL, scheme and all ("" while nothing's typed). */
  value: string;
  /** The scheme shown while the URL is empty (a saved one being replaced
   * keeps its own); `https://` when not given. */
  defaultScheme?: UrlScheme;
  onChange: (url: string) => void;
  invalid?: boolean;
}

/** The box's look, the field look (`fieldClasses`) drawn on the wrapper so
 * the scheme and the text read as one field: one ring, the focus ring when
 * either part has the focus. */
function frameClasses(invalid: boolean | undefined, readOnly: boolean | undefined, className?: string): string {
  return cn(
    "flex w-full overflow-hidden rounded-sm bg-surface ring-1 ring-inset ring-edge",
    !readOnly && "focus-within:ring-2 focus-within:ring-focus",
    invalid && "ring-danger-edge focus-within:ring-danger-edge",
    className,
  );
}

const SCHEME_PART = "flex shrink-0 items-center border-r border-hairline bg-wash pl-2.5 font-mono text-[13px] text-muted";

/** A URL box with its scheme built into its left end (DESIGN.md, "Fields"):
 * `https://` by default, `http://` a pick away, so nobody types one. A
 * pasted or typed `https://` / `http://` moves into the scheme, so a full
 * URL pasted from elsewhere lands as it should. `readOnly` shows a saved URL
 * as it came back, its scheme fixed. `id` goes on the text box, so a
 * `FormField` label points at it. */
export const UrlInput = forwardRef<HTMLInputElement, UrlInputProps>(function UrlInput(
  { value, onChange, invalid, readOnly, className, disabled, defaultScheme, ...rest },
  ref,
) {
  // The scheme picked while the text is empty (the URL then reads as "").
  const [picked, setPicked] = useState<UrlScheme>(() => splitUrl(value, defaultScheme).scheme);
  const { scheme, rest: text } = splitUrl(value, picked);
  const named = schemeOf(value) !== null;

  function type(next: string) {
    // A scheme typed or pasted at the start moves into the scheme part.
    const typed = splitUrl(next, scheme);
    if (typed.scheme !== scheme) setPicked(typed.scheme);
    onChange(joinUrl(typed.scheme, typed.rest));
  }

  function pick(next: UrlScheme) {
    setPicked(next);
    onChange(joinUrl(next, text));
  }

  return (
    <div className={frameClasses(invalid, readOnly, className)}>
      {readOnly ? (
        // A saved URL keeps its scheme; one the server couldn't read (the
        // bare masked stand-in) shows none.
        named && <span className={cn(SCHEME_PART, "pr-2.5")}>{scheme}</span>
      ) : (
        <Field as="span" className="contents" disabled={disabled}>
          <Label className="sr-only">Scheme</Label>
          <Listbox value={scheme} onChange={pick} disabled={disabled}>
            <ListboxButton
              className={cn(
                SCHEME_PART,
                "cursor-pointer gap-0.5 pr-1.5 hover:text-foreground focus:outline-none data-focus:text-foreground data-open:text-foreground",
              )}
            >
              {scheme}
              <ChevronDownIcon aria-hidden className="size-3.5" />
            </ListboxButton>
            <ListboxOptions
              anchor="bottom start"
              transition
              className={cn(
                "z-50 w-max min-w-36 rounded-lg border border-hairline bg-surface py-1 shadow-lg outline-none",
                "[--anchor-gap:0.25rem] [--anchor-padding:0.75rem] transition duration-100 ease-out data-closed:opacity-0",
              )}
            >
              {URL_SCHEMES.map((option) => (
                <ListboxOption
                  key={option}
                  value={option}
                  className="group relative cursor-pointer py-2 pr-9 pl-3 font-mono text-[13px] text-foreground select-none data-focus:bg-wash"
                >
                  {option}
                  <CheckIcon
                    aria-hidden
                    className="invisible absolute inset-y-0 right-3 my-auto size-4 text-signal group-data-selected:visible"
                  />
                </ListboxOption>
              ))}
            </ListboxOptions>
          </Listbox>
        </Field>
      )}
      <input
        ref={ref}
        {...rest}
        type="text"
        inputMode="url"
        autoComplete="off"
        spellCheck={false}
        readOnly={readOnly}
        disabled={disabled}
        aria-invalid={invalid || undefined}
        value={readOnly ? (named ? text : value) : text}
        onChange={(event) => type(event.target.value)}
        className={cn(
          "block min-w-0 flex-1 border-0 bg-transparent px-2.5 py-1.5 font-mono text-[13px] text-foreground",
          "placeholder:text-faint focus:ring-0 focus:outline-none sm:leading-6",
          readOnly && "text-muted",
          disabled && "cursor-not-allowed opacity-50",
        )}
      />
    </div>
  );
});
