"use client";

import { Fragment, type ReactNode } from "react";
import { Dialog, DialogBackdrop, DialogPanel, DialogTitle, Description, Transition } from "@headlessui/react";
import { XMarkIcon } from "@heroicons/react/20/solid";

import { cn } from "./cn";

// Panel widths, named so a caller picks a size rather than a class. Full
// width below its cap: a phone has no room for a gutter, and a drawer that
// keeps one reads as a misplaced modal.
const WIDTHS = {
  md: "max-w-md",
  lg: "max-w-lg",
  xl: "max-w-xl",
  "2xl": "max-w-2xl",
  "4xl": "max-w-4xl",
} as const;

export type DrawerWidth = keyof typeof WIDTHS;

/** The app's surface for a form over a page (DESIGN.md, "Forms and
 * drawers"; modals are only for a yes or no), and for one record's detail
 * over its list (a run's drawer: `above`, `wrapTitle`): a right-side panel with a
 * pinned header, a scrolling body, and an optional pinned footer whose
 * buttons submit the body's form through the `form` attribute.
 *
 * Rides Headless UI's Dialog for what a hand-rolled one gets wrong: the
 * focus trap and outside-click test count child portals as inside (a
 * Combobox or Select menu anchored to the document root stays usable),
 * Escape closes the innermost thing first, and background scroll, inert and
 * focus return come with it. Presentational: the caller owns `open` and
 * every consequence of a close.
 *
 * Its own Transition root carries `appear` (a drawer mounted already open
 * still slides in) and `afterLeave`, the signal a caller that mounts the
 * drawer's content only while open must wait for before unmounting, or the
 * panel vanishes mid-slide. (Ported from OpenBower's Drawer.) */
export function Drawer({
  open,
  onClose,
  title,
  above,
  wrapTitle = false,
  description,
  width = "xl",
  footer,
  afterLeave,
  children,
}: {
  open: boolean;
  onClose: () => void;
  title: ReactNode;
  /** A line over the title (a record's status, where it belongs). */
  above?: ReactNode;
  /** Let the title wrap instead of truncating to one line (a post's
   * headline, which is the record's name and too long for one line). The
   * title clamps itself: a clamp here would clip a link's focus ring. */
  wrapTitle?: boolean;
  /** One line under the title saying what this is for (or, for a record, its
   * facts). */
  description?: ReactNode;
  width?: DrawerWidth;
  /** Pinned under the scrolling body; omitted leaves the body flush. */
  footer?: ReactNode;
  afterLeave?: () => void;
  children: ReactNode;
}) {
  return (
    <Transition show={open} appear as={Fragment} afterLeave={afterLeave}>
      <Dialog onClose={onClose} className="relative z-50">
        <DialogBackdrop
          transition
          className="fixed inset-0 bg-ink/40 transition duration-300 ease-out data-closed:opacity-0 data-leave:duration-200 motion-reduce:transition-none dark:bg-ink/70"
        />
        <DialogPanel
          transition
          className={cn(
            "fixed inset-y-0 right-0 flex w-full flex-col bg-canvas shadow-xl ring-1 ring-hairline",
            "transition duration-300 ease-out data-closed:translate-x-full",
            "data-leave:duration-200 data-leave:ease-in motion-reduce:transition-none",
            WIDTHS[width],
          )}
        >
          <div className="flex shrink-0 items-start justify-between gap-2 border-b border-hairline px-6 py-4">
            <div className="min-w-0">
              {above && <div className="mb-1 text-sm text-muted">{above}</div>}
              <DialogTitle
                className={cn(
                  "text-base font-semibold text-foreground",
                  wrapTitle ? "[overflow-wrap:anywhere]" : "truncate",
                )}
              >
                {title}
              </DialogTitle>
              {description && (
                <Description as="div" className="mt-0.5 text-sm text-muted">
                  {description}
                </Description>
              )}
            </div>
            <button
              type="button"
              onClick={onClose}
              className="-mr-2 shrink-0 rounded-sm p-2 text-faint hover:bg-wash hover:text-foreground"
            >
              <span className="sr-only">Close</span>
              <XMarkIcon aria-hidden className="size-5" />
            </button>
          </div>

          <div className="min-h-0 flex-1 overflow-y-auto px-6 py-5">{children}</div>

          {footer !== undefined && <div className="shrink-0 border-t border-hairline px-6 py-4">{footer}</div>}
        </DialogPanel>
      </Dialog>
    </Transition>
  );
}
