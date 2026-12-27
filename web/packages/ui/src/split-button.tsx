"use client";

import type { Ref } from "react";
import { ChevronDownIcon } from "@heroicons/react/20/solid";

import { Button, buttonClasses, type ButtonProps, type ButtonVariant } from "./button";
import { cn } from "./cn";
import { Dropdown, DropdownActionItem, DropdownButton, DropdownMenu, type DropdownAction } from "./dropdown";

export type SplitButtonProps = {
  /** The chevron's name for a screen reader ("More ways to start"). */
  menuLabel: string;
  /** Every way to do the job, the common one first: the button does it, so
   * that one is never off. */
  items: [Omit<DropdownAction, "off">, ...DropdownAction[]];
  variant?: ButtonVariant;
  size?: ButtonProps["size"];
  loading?: boolean;
  className?: string;
  ref?: Ref<HTMLButtonElement>;
};

/** A button that does the common way of a job (Start), joined to a chevron
 * whose menu lists every way to do it, the common one first (DESIGN.md,
 * "Split buttons"). `className` goes on both halves (a height, e.g. the
 * header's `HEADER_BUTTON_CLASS`); `ref` is the main button's, to focus it. */
export function SplitButton({
  menuLabel,
  items,
  variant = "outline",
  size = "sm",
  loading = false,
  className,
  ref,
}: SplitButtonProps) {
  const [common] = items;
  return (
    <div className="inline-flex">
      <Button
        ref={ref}
        variant={variant}
        size={size}
        loading={loading}
        onClick={common.onSelect}
        className={cn("rounded-r-none", className)}
      >
        {common.label}
      </Button>
      <Dropdown>
        <DropdownButton
          aria-label={menuLabel}
          disabled={loading}
          className={cn(
            buttonClasses({ variant, size }),
            // One border between the halves: an outline's is shared, a
            // filled button's is a faint line.
            variant === "outline" ? "-ml-px" : "border-l border-paper/30",
            // As wide as the header's "⋯" on a phone, so it's easy to tap.
            "w-10 rounded-l-none px-0 sm:w-8",
            className,
          )}
        >
          <ChevronDownIcon aria-hidden className="size-4" />
        </DropdownButton>
        <DropdownMenu className="w-64">
          {items.map((item) => (
            <DropdownActionItem key={item.label} action={item} />
          ))}
        </DropdownMenu>
      </Dropdown>
    </div>
  );
}
