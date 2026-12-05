import Link from "next/link";
import type { ComponentProps } from "react";
import { buttonClasses } from "@magpie/ui";

/** A next/link in Button's coat, for in-app navigation that looks like an
 * action. Lives above the route groups so not-found pages can use it too. */
export function LinkButton({
  variant = "primary",
  size = "md",
  className,
  children,
  ...rest
}: {
  variant?: Parameters<typeof buttonClasses>[0]["variant"];
  size?: Parameters<typeof buttonClasses>[0]["size"];
  className?: string;
} & Omit<ComponentProps<typeof Link>, "className">) {
  return (
    <Link {...rest} className={buttonClasses({ variant, size }, className)}>
      {children}
    </Link>
  );
}
