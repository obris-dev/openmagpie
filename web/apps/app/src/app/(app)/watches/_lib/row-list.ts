import { cn } from "@magpie/ui";

/** The classes every list inside a step shares (Extract's fields, a delivery
 * step's rows, Webhook's headers; DESIGN.md, "A list inside a step"), its
 * components in `_components/step-forms/row-list.tsx`. Each list keeps its
 * own column widths, written out whole in its file so Tailwind finds them
 * (`sm:grid-cols-[…_2rem]`, the × last). */

/** The list's frame. Not overflow-hidden, which would clip its boxes' focus
 * rings (DESIGN.md, Focus): its first and last rows round their own
 * corners. */
export const LIST_FRAME = "rounded-sm border border-hairline bg-surface";

/** A box inside the list: no frame of its own (the list's hairlines are its
 * edges), the focus ring drawn inside it, and a red one when it's wrong. */
export function cell(invalid: boolean, className?: string): string {
  return cn("rounded-none bg-transparent", !invalid && "ring-0", className);
}

/** A row: on a phone its first box and its × side by side, the second box
 * under them; from `sm` the list's own `grid`. */
export function rowClass(grid: string): string {
  return cn("grid grid-cols-[minmax(0,1fr)_2.75rem]", grid);
}

/** Where a row's second box sits: under the first on a phone, beside it
 * from `sm` with a line between. */
export const SECOND_CELL =
  "col-span-2 row-start-2 min-w-0 sm:col-span-1 sm:col-start-2 sm:row-start-1 sm:border-l sm:border-hairline";
