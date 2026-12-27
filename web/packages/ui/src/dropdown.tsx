"use client";

import {
  Menu,
  MenuButton,
  MenuItem,
  MenuItems,
  MenuSeparator,
  type MenuItemsProps,
  type MenuProps,
} from "@headlessui/react";
import { useId } from "react";
import Link from "next/link";
import { cn } from "./cn";
import type { ComponentPropsWithoutRef, ReactNode } from "react";

/** The flat button menu, on Headless UI's Menu (adapted from the paid kit's
 * shape, restyled to the theme roles): keyboard navigation, focus return,
 * outside-click, and viewport-aware anchoring replace the hand-rolled
 * backdrop-button pattern. An `href` item is a next/link (a client-side
 * transition); anything else is a button. */
export function Dropdown(props: MenuProps) {
  return <Menu {...props} />;
}

export const DropdownButton = MenuButton;

export function DropdownMenu({
  anchor = "bottom end",
  className,
  ...props
}: { className?: string } & Omit<MenuItemsProps, "as" | "className">) {
  return (
    <MenuItems
      {...props}
      transition
      anchor={anchor}
      className={cn(
        "z-50 w-48 overflow-hidden rounded-lg border border-hairline bg-surface py-1 shadow-lg outline-none",
        "[--anchor-gap:0.5rem] [--anchor-padding:0.75rem] transition duration-100 ease-out data-closed:scale-95 data-closed:opacity-0",
        className,
      )}
    />
  );
}

const ITEM_CLASSES =
  "block w-full px-4 py-2.5 text-left text-sm font-medium text-foreground data-focus:bg-wash data-disabled:opacity-40";

export function DropdownItem({
  href,
  className,
  children,
  ...props
}: { href?: string; className?: string; children: ReactNode } & Omit<
  ComponentPropsWithoutRef<"button">,
  "className" | "children"
>) {
  return (
    // `disabled` reaches BOTH: the button so it cannot be activated,
    // and MenuItem so Headless UI knows. Without the second, the item
    // keeps its place in the arrow-key ring and never gets
    // data-disabled, so a constraint expressed only by disabling is
    // invisible and still focusable.
    <MenuItem disabled={props.disabled}>
      {href ? (
        <Link href={href} className={cn(ITEM_CLASSES, className)}>
          {children}
        </Link>
      ) : (
        <button type="button" className={cn(ITEM_CLASSES, className)} {...props}>
          {children}
        </button>
      )}
    </MenuItem>
  );
}

/** An action in a menu, as a page header's "⋯" and a split button list
 * them: a label, and a second line saying what it gives. `off` (why it
 * can't be done now) keeps it in place, reachable by the arrow keys and
 * doing nothing (`aria-disabled`), with the reason as that line, read with
 * it by a screen reader. Only the label dims, so the reason reads at full
 * contrast. */
export type DropdownAction = {
  label: string;
  description?: string;
  off?: string;
  danger?: boolean;
  onSelect: () => void;
};

export function DropdownActionItem({ action, className }: { action: DropdownAction; className?: string }) {
  const secondId = useId();
  const second = action.off ?? action.description;
  return (
    <DropdownItem
      onClick={action.off ? undefined : action.onSelect}
      aria-disabled={action.off ? true : undefined}
      aria-describedby={second ? secondId : undefined}
      className={cn("py-3", action.danger && "text-danger", className)}
    >
      <span className={cn("block", action.off && "opacity-40")}>{action.label}</span>
      {second && (
        <span id={secondId} className="block text-xs font-normal text-muted">
          {second}
        </span>
      )}
    </DropdownItem>
  );
}

/** A hairline between a menu's groups, as before Delete. */
export function DropdownDivider({ className }: { className?: string }) {
  return <MenuSeparator className={cn("my-1 h-px bg-hairline", className)} />;
}
