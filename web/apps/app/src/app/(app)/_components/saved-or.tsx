"use client";

import { useEffect, useRef, useState } from "react";
import { Input, UrlInput, buttonClasses, cn, schemeOf } from "@magpie/ui";

import { TOUCH_TARGET } from "@/app/_lib/touch";

import { cell } from "@/app/_lib/row-list";

/** A value that may be a saved secret (a URL, an auth secret, a header's value).
 * A saved one is shown as it came back (masked) with "Replace", which empties
 * the box to type a new one; "Keep the saved one" puts it back, so nothing
 * saved is half-edited. Focus follows: into the box on Replace, back to
 * Replace on Keep. `inList` draws it as a box inside a list row. */
export function SavedOr({
  id,
  label,
  saved,
  shown,
  value,
  url,
  invalid,
  describedBy,
  type,
  openFocus,
  inList,
  boxLabel,
  placeholder,
  onChange,
}: {
  id: string;
  /** What the box is, for "Replace <label>" ("URL", "Token", "header 2's value"). */
  label: string;
  /** What the server sent back, the saved value's stand-in; null for none. */
  saved: string | null;
  /** How the saved value reads ("Saved", the masked URL). */
  shown: string;
  value: string;
  /** A URL: its scheme built into the box (`UrlInput`), a saved one's kept
   * when it's replaced. */
  url?: boolean;
  invalid: boolean;
  /** The id of the line that says what's wrong under it. */
  describedBy?: string;
  type?: "password";
  /** The drawer's first focus as it opens (a new target's URL). */
  openFocus?: boolean;
  inList?: boolean;
  /** The box's own name, where no label sits over it (a list's cell). */
  boxLabel?: string;
  /** What goes in the box, a short phrase (DESIGN.md: never a sample value). */
  placeholder?: string;
  onChange: (value: string) => void;
}) {
  const box = useRef<HTMLInputElement>(null);
  const replace = useRef<HTMLButtonElement>(null);
  // Where the focus goes once the swap has drawn (the button pressed is gone).
  const moveTo = useRef<"box" | "replace" | null>(null);
  useEffect(() => {
    const target = moveTo.current;
    moveTo.current = null;
    if (target === "box") box.current?.focus();
    else if (target === "replace") replace.current?.focus();
  });
  // Replacing is its own state, not "the value isn't the stand-in": typing
  // the stand-in's text into the box keeps it a box. It starts from the
  // value, so a box drawn again (its auth kind picked again) that was being
  // replaced is still a box, not "Saved" over what was typed.
  const [replacing, setReplacing] = useState(() => saved !== null && value !== saved);
  const boxClass = inList ? cell(invalid, "font-mono") : undefined;
  if (saved !== null && !replacing) {
    return (
      <div className={cn("flex items-center gap-2", inList && "pr-1")}>
        {url ? (
          <UrlInput id={id} readOnly value={shown} onChange={() => {}} invalid={invalid} aria-describedby={describedBy} />
        ) : (
          <Input
            id={id}
            readOnly
            aria-label={boxLabel}
            value={shown}
            invalid={invalid}
            aria-describedby={describedBy}
            className={cn(boxClass, "text-muted")}
          />
        )}
        <button
          ref={replace}
          type="button"
          aria-label={`Replace ${label}`}
          className={buttonClasses({ variant: inList ? "ghost" : "outline", size: inList ? "sm" : "md" }, "max-sm:min-h-11")}
          onClick={() => {
            moveTo.current = "box";
            setReplacing(true);
            onChange("");
          }}
        >
          Replace
        </button>
      </div>
    );
  }
  return (
    <div className={cn(!inList && "space-y-1")}>
      {url ? (
        <UrlInput
          ref={box}
          id={id}
          defaultScheme={schemeOf(saved ?? "") ?? undefined}
          data-autofocus={openFocus || undefined}
          value={value}
          onChange={onChange}
          invalid={invalid}
          aria-describedby={describedBy}
        />
      ) : (
        <Input
          ref={box}
          id={id}
          aria-label={boxLabel}
          type={type}
          // A password box with "off" is still offered the person's login, and
          // password managers offer to save a token typed in one.
          autoComplete={type === "password" ? "new-password" : "off"}
          data-1p-ignore
          data-lpignore="true"
          data-bwignore
          data-form-type="other"
          placeholder={placeholder}
          data-autofocus={openFocus || undefined}
          value={value}
          invalid={invalid}
          aria-describedby={describedBy}
          className={boxClass}
          onChange={(event) => onChange(event.target.value)}
        />
      )}
      {saved !== null && (
        <button
          type="button"
          onClick={() => {
            moveTo.current = "replace";
            setReplacing(false);
            onChange(saved);
          }}
          className={cn(
            TOUCH_TARGET,
            "text-xs text-muted underline underline-offset-2 hover:text-foreground max-sm:min-h-11",
            inList && "px-3 pb-1.5",
          )}
        >
          Keep the saved one
        </button>
      )}
    </div>
  );
}
