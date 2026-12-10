"use client";

import { Popover as HeadlessPopover, PopoverButton, PopoverPanel as HeadlessPanel, type PopoverPanelProps } from "@headlessui/react";
import type { ComponentProps } from "react";
import { cn } from "./cn";

/** A panel that opens from a button and holds a small form (a time range),
 * on Headless UI's Popover, styled as the menu (`Dropdown`) is: focus moves
 * into the panel as it opens (`focus`) and back to its button as it closes,
 * Escape and an outside click close it, and it anchors to stay on screen.
 * Close it from inside with the panel's render prop (`{({ close }) => …}`). */
export function Popover(props: ComponentProps<typeof HeadlessPopover>) {
  return <HeadlessPopover {...props} />;
}

export { PopoverButton };

export function PopoverPanel({
  anchor = "bottom end",
  className,
  ...props
}: { className?: string } & Omit<PopoverPanelProps, "as" | "className">) {
  return (
    <HeadlessPanel
      {...props}
      focus
      transition
      anchor={anchor}
      className={cn(
        "z-50 rounded-lg border border-hairline bg-surface shadow-lg outline-none",
        "[--anchor-gap:0.5rem] [--anchor-padding:1rem] transition duration-100 ease-out data-closed:scale-95 data-closed:opacity-0",
        className,
      )}
    />
  );
}
