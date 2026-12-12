"use client";

import type { ReactNode } from "react";
import { Disclosure, DisclosureButton, DisclosurePanel } from "@headlessui/react";
import { ChevronRightIcon } from "@heroicons/react/20/solid";

/** A form's settings that have a good default (reading linked pages),
 * collapsed under "Advanced" (DESIGN.md, "Forms and drawers"): the form asks
 * what its job needs, and these are there for when you already know you want
 * one. The heading names each one off its default ("Advanced | Skips linked
 * articles"), so a change is never hidden. Opens on its own when one of its
 * fields has an error (`open`). */
export function AdvancedSettings({
  changed,
  open = false,
  children,
}: {
  /** Each setting off its default, in a word or two. */
  changed: string[];
  open?: boolean;
  children: ReactNode;
}) {
  return (
    // Keyed on `open` so an error arriving later opens it.
    <Disclosure key={String(open)} as="div" defaultOpen={open} className="border-t border-hairline pt-4">
      <DisclosureButton className="group flex w-full min-w-0 items-center gap-1.5 rounded-sm text-left text-sm">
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
      </DisclosureButton>
      <DisclosurePanel className="space-y-6 pt-5">{children}</DisclosurePanel>
    </Disclosure>
  );
}
