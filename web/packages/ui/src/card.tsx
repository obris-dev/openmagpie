import { cn } from "./cn";
import type { HTMLAttributes } from "react";

export type CardProps = HTMLAttributes<HTMLDivElement>;

/**
 * Plain surface, flat, simple shadow, rounded-lg. No layered glass effects.
 */
export function Card({ className, ...rest }: CardProps) {
  return (
    <div
      {...rest}
      className={cn(
        "rounded-lg bg-paper text-ink shadow",
        "dark:bg-ink-soft dark:text-paper",
        className,
      )}
    />
  );
}
