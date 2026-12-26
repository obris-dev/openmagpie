"use client";

import type { ReactNode } from "react";
import Link from "next/link";
import { EllipsisHorizontalIcon } from "@heroicons/react/20/solid";
import {
  Dropdown,
  DropdownActionItem,
  DropdownButton,
  DropdownDivider,
  DropdownMenu,
  buttonClasses,
  cn,
} from "@magpie/ui";

/** An action a page offers beside its main one (Edit, Resync, Delete): an
 * item in the "⋯" menu. One the page's state rules out stays there, off,
 * with `off` (why) as its second line (DESIGN.md, "Acting on rows"): an
 * action is off exactly when it has a reason. A `shown` one (a page's Edit)
 * is a button beside the main action from `sm` up, and in the menu on a
 * phone; it's never off. */
export type HeaderAction = { label: string; onSelect: () => void; danger?: boolean } & (
  | { shown: true; off?: never }
  | { shown?: never; off?: string }
);

/** A header button a little taller on a phone, so it's easy to tap: pass it
 * as the `className` of a page's main action buttons. */
export const HEADER_BUTTON_CLASS = "h-10 sm:h-8";

/** A page's title row (see DESIGN.md, "Detail"): a detail page's parent link
 * on its own line above, then the title with the page's range and actions on
 * the right, their tops level with the title's, and a one-line description
 * under the title. The actions never move when a description comes or goes.
 *
 * The row holds the range, the `shown` secondary actions (from `sm` up), the
 * page's main `actions`, and a "⋯" menu with its other secondary actions,
 * plain ones first and a destructive one (Delete) last after a divider; on a
 * phone the shown ones join the menu. On a phone the title takes its own
 * line (never cut short) and the row sits under it, so the header stays two
 * lines however many actions a page gains. */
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
  const shown = secondary.filter((action) => action.shown);
  const plain = secondary.filter((action) => !action.danger);
  const destructive = secondary.filter((action) => action.danger);
  // Below `sm`, the shown actions are in the menu too: the menu button shows
  // at every width only when something isn't a shown button.
  const menuEverywhere = shown.length < secondary.length;
  // Delete sits after a divider when something plain is above it in the menu
  // (on a phone every action is in it; from `sm` up, the shown ones aren't).
  const inWideMenu = (action: HeaderAction) => !action.shown;
  const dividerOnPhone = plain.length > 0 && destructive.length > 0;
  const dividerWide = plain.some(inWideMenu) && destructive.some(inWideMenu);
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
            {shown.map((action) => (
              <SecondaryButton key={action.label} action={action} />
            ))}
            {actions}
            {secondary.length > 0 && (
              <Dropdown>
                <DropdownButton
                  className={cn(
                    buttonClasses({ variant: "outline", size: "sm" }),
                    HEADER_BUTTON_CLASS,
                    "w-10 px-0 sm:w-8",
                    !menuEverywhere && "sm:hidden",
                  )}
                >
                  <span className="sr-only">More actions</span>
                  <EllipsisHorizontalIcon aria-hidden className="size-5" />
                </DropdownButton>
                <DropdownMenu className="w-64">
                  {plain.map((action) => (
                    <MenuAction key={action.label} action={action} />
                  ))}
                  {dividerOnPhone && <DropdownDivider className={dividerWide ? undefined : "sm:hidden"} />}
                  {destructive.map((action) => (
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

/** A shown secondary action as a button: from `sm` up only (the "⋯" menu
 * holds it on a phone). */
function SecondaryButton({ action }: { action: HeaderAction }) {
  return (
    <button
      type="button"
      onClick={action.onSelect}
      className={cn(
        buttonClasses({ variant: "outline", size: "sm" }),
        HEADER_BUTTON_CLASS,
        "hidden sm:inline-flex",
        action.danger && "text-danger",
      )}
    >
      {action.label}
    </button>
  );
}

/** A secondary action in the "⋯" menu; a shown one only on a phone. */
function MenuAction({ action }: { action: HeaderAction }) {
  return <DropdownActionItem action={action} className={action.shown ? "sm:hidden" : undefined} />;
}
