import type { ComponentProps } from "react";

import { cn } from "./cn";

// A list page's table (see DESIGN.md, "List"): no container, full width,
// hairline rows, sentence-case muted headers. The first and last cells sit
// flush with the page's content edge.

export function Table({ className, ...rest }: ComponentProps<"table">) {
  return (
    <div className="-mx-1 overflow-x-auto px-1">
      <table {...rest} className={cn("w-full text-left text-sm", className)} />
    </div>
  );
}

export function TableHead({ className, ...rest }: ComponentProps<"thead">) {
  return <thead {...rest} className={cn("border-b border-hairline", className)} />;
}

export function TableBody({ className, ...rest }: ComponentProps<"tbody">) {
  return <tbody {...rest} className={cn("divide-y divide-hairline", className)} />;
}

export function TableRow(props: ComponentProps<"tr">) {
  return <tr {...props} />;
}

export function TableHeader({ className, ...rest }: ComponentProps<"th">) {
  return (
    <th
      scope="col"
      {...rest}
      className={cn("whitespace-nowrap px-3 py-2 text-xs font-medium text-muted first:pl-0 last:pr-0", className)}
    />
  );
}

export function TableCell({ className, ...rest }: ComponentProps<"td">) {
  return <td {...rest} className={cn("px-3 py-3 text-muted first:pl-0 last:pr-0", className)} />;
}
