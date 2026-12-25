"use client";

import { useId, useState, type ReactNode } from "react";
import { ChevronRightIcon } from "@heroicons/react/20/solid";

/** A form's settings that have a good default (reading linked pages),
 * collapsed under "Advanced" (DESIGN.md, "Forms and drawers"): the form asks
 * what its job needs, and these are there for when you already know you want
 * one. The heading names each one off its default ("Advanced | Skips linked
 * articles"), so a change is never hidden. Opens on its own when one of its
 * fields has an error (`open`; a count opens it again each time it goes up,
 * for a Save stopped again after it was closed); nothing from outside closes it or redraws it,
 * so a check that comes and goes as someone types inside it leaves the box
 * they're typing in alone, and closing it keeps what's in it as it was. */
export function AdvancedSettings({
  changed,
  open = false,
  children,
}: {
  /** Each setting off its default, in a word or two. */
  changed: string[];
  open?: boolean | number;
  children: ReactNode;
}) {
  const panelId = useId();
  const [shown, setShown] = useState(Boolean(open));
  // `open` turning true or to a new count (an error arriving) opens it; it turning false
  // (the error fixed) leaves it as it is. Adjusted while rendering, React's
  // pattern for state that follows a prop, so there's no closed frame first.
  const [wasOpen, setWasOpen] = useState(open);
  if (open !== wasOpen) {
    setWasOpen(open);
    if (open) setShown(true);
  }
  return (
    <div className="border-t border-hairline pt-4">
      <button
        type="button"
        aria-expanded={shown}
        aria-controls={panelId}
        data-open={shown || undefined}
        onClick={() => setShown((current) => !current)}
        className="group flex w-full min-w-0 items-center gap-1.5 rounded-sm text-left text-sm"
      >
        <ChevronRightIcon aria-hidden className="size-4 shrink-0 text-muted transition-transform group-data-open:rotate-90" />
        <span className="font-medium text-foreground">Advanced</span>
        {changed.length > 0 && (
          <span className="min-w-0 truncate text-muted">
            {changed.map((item) => (
              <span key={item}>
                {/* Muted, as every meta-line pipe; one line that truncates,
                    so MetaLine's wrapping isn't needed here. */}
                <span aria-hidden className="mx-2">
                  |
                </span>
                {item}
              </span>
            ))}
          </span>
        )}
      </button>
      {/* Hidden, not removed, while closed: what's in it keeps its state
          (a box mid-edit, a saved value being replaced) through a close and
          reopen. */}
      <div id={panelId} hidden={!shown} className="space-y-6 pt-5">
        {children}
      </div>
    </div>
  );
}
