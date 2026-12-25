"use client";

import { useId, type ReactNode } from "react";
import Link from "next/link";
import { EllipsisHorizontalIcon } from "@heroicons/react/20/solid";
import { Dropdown, DropdownButton, DropdownItem, DropdownMenu, buttonClasses, cn } from "@magpie/ui";

/** An action a page offers beside its main one (Edit, Delete): a button on a
 * wide screen, an item in the "⋯" menu on a phone. One the page's state rules
 * out stays in place, off, with `off` (why) in sight beside it (DESIGN.md,
 * "Acting on rows"): an action is off exactly when it has a reason. */
export type HeaderAction = { label: string; onSelect: () => void; danger?: boolean; off?: string };

/** A header button a little taller on a phone, so it's easy to tap: pass it
 * as the `className` of a page's main action buttons. */
export const HEADER_BUTTON_CLASS = "h-10 sm:h-8";

/** A page's title row (see DESIGN.md, "Detail"): a detail page's parent link
 * on its own line above, then the title with the page's range and actions on
 * the right, their tops level with the title's, and a one-line description
 * under the title. The actions never move when a description comes or goes.
 *
 * On a phone the title takes its own line (never cut short) and one row sits
 * under it: the range on the left, the page's main `actions` and a "⋯" menu of
 * its `secondary` actions on the right, so the header stays two lines however
 * many actions a page gains. From `sm` up, the secondary actions are buttons:
 * the plain ones before the main actions, a destructive one (Delete) last. */
export function PageHeader({
  title,
  titleAction,
  description,
  parent,
  status,
  range,
  actions,
  secondary = [],
}: {
  /** The page's name: text, or a control that edits it in place (a watch's). */
  title: ReactNode;
  /** A control beside the title, outside the heading (a watch's rename
   * pencil), so the heading reads as the name alone. */
  titleAction?: ReactNode;
  description?: ReactNode;
  parent?: { label: string; href: string };
  status?: ReactNode;
  /** The time range the page's numbers cover, before the actions. */
  range?: ReactNode;
  /** The page's main action(s) (a feed's Pause / Resume, a watch's Pause / Start), always shown as buttons. */
  actions?: ReactNode;
  secondary?: HeaderAction[];
}) {
  const plain = secondary.filter((action) => !action.danger);
  const destructive = secondary.filter((action) => action.danger);
  const hasRow = Boolean(range || actions || secondary.length > 0);

  return (
    <header>
      {parent && (
        <Link href={parent.href} className="mb-1 inline-block text-sm font-medium text-accent hover:underline">
          {parent.label}
        </Link>
      )}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:gap-x-6">
        <div className="min-w-0 sm:flex-1">
          <div className="flex min-w-0 items-start gap-3 sm:items-center">
            {/* A title being edited (a watch's rename field) isn't clipped: the
                field reaches 6px past the text so its words line up, and a
                truncating heading cut its ring off on the left. */}
            <h1 className="min-w-0 break-words text-2xl font-semibold tracking-tight text-foreground sm:truncate sm:has-[input]:overflow-visible">
              {title}
            </h1>
            {titleAction}
            {status}
          </div>
          {/* `empty:hidden`: a description that renders nothing (a range with no
              exact times to add) leaves no gap. */}
          {/* A div, not a p: a description may be a line with structure (a
              connection's status `MetaLine`). */}
          {description && <div className="mt-1 text-sm text-muted empty:hidden">{description}</div>}
        </div>
        {hasRow && (
          <div className="flex shrink-0 items-center justify-end gap-2 sm:justify-start">
            {range && <div className="mr-auto sm:mr-0">{range}</div>}
            {plain.map((action) => (
              <SecondaryButton key={action.label} action={action} />
            ))}
            {actions}
            {destructive.map((action) => (
              <SecondaryButton key={action.label} action={action} />
            ))}
            {secondary.length > 0 && (
              <Dropdown>
                <DropdownButton
                  className={cn(buttonClasses({ variant: "outline", size: "sm" }), HEADER_BUTTON_CLASS, "w-10 px-0 sm:hidden")}
                >
                  <span className="sr-only">More actions</span>
                  <EllipsisHorizontalIcon aria-hidden className="size-5" />
                </DropdownButton>
                <DropdownMenu>
                  {secondary.map((action) => (
                    <MenuAction key={action.label} action={action} />
                  ))}
                </DropdownMenu>
              </Dropdown>
            )}
          </div>
        )}
      </div>
    </header>
  );
}

/** A secondary action as a button: from `sm` up only (the "⋯" menu holds it
 * on a phone). Off, it stays focusable (`aria-disabled`) with its reason
 * right under it, so the header keeps its width (as Saved signals' New
 * signal); the reason hangs below the row, so the button stays level with
 * its neighbours. */
function SecondaryButton({ action }: { action: HeaderAction }) {
  const reasonId = useId();
  const button = (
    <button
      type="button"
      aria-disabled={action.off ? true : undefined}
      aria-describedby={action.off ? reasonId : undefined}
      onClick={action.off ? undefined : action.onSelect}
      className={cn(
        buttonClasses({ variant: "outline", size: "sm" }),
        "hidden sm:inline-flex",
        action.danger && "text-danger",
        action.off && "opacity-50",
      )}
    >
      {action.label}
    </button>
  );
  if (!action.off) return button;
  return (
    <div className="relative hidden sm:inline-flex">
      {button}
      <span id={reasonId} className="absolute top-full right-0 mt-1 text-xs whitespace-nowrap text-muted">
        {action.off}
      </span>
    </div>
  );
}

/** A secondary action in the phone's "⋯" menu: off, it keeps its place
 * with its reason on a second line. Only the label dims, so the reason
 * reads at full contrast. */
function MenuAction({ action }: { action: HeaderAction }) {
  const reasonId = useId();
  return (
    <DropdownItem
      onClick={action.off ? undefined : action.onSelect}
      disabled={Boolean(action.off)}
      aria-describedby={action.off ? reasonId : undefined}
      className={cn("py-3 data-disabled:opacity-100", action.danger && "text-danger")}
    >
      <span className={cn("block", action.off && "opacity-40")}>{action.label}</span>
      {action.off && (
        <span id={reasonId} className="block text-xs text-muted">
          {action.off}
        </span>
      )}
    </DropdownItem>
  );
}
