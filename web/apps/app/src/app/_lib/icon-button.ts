/** The two small icon buttons the app's rows use (DESIGN.md, "Radius" and
 * "Focus": 6px corners, the global focus ring, no focus styling of their
 * own), each 44px on a phone. A row's own control (its ⋯ menu, a pencil):
 * muted, as the lists' row menus are. */
export const ROW_ICON_BUTTON =
  "inline-grid shrink-0 place-items-center rounded-sm p-1 text-muted hover:bg-wash hover:text-foreground data-open:bg-wash disabled:pointer-events-none disabled:opacity-40 max-sm:size-11";

/** The pencil beside a page title: a 24px box centered on the title's first
 * line (32px, so 4px down), whether the name fits one line or wraps, tucked
 * close to it; on a phone, a 44px invisible hit area around it rather than a
 * bigger box, so the icon stays beside the name. */
export const TITLE_ICON_BUTTON =
  "relative mt-1 -ml-1 inline-grid shrink-0 self-start place-items-center rounded-sm p-1 text-muted hover:bg-wash hover:text-foreground max-sm:before:absolute max-sm:before:-inset-2.5 max-sm:before:content-['']";

/** A row's remove ×: always visible, faint until hovered or focused, as the
 * feed form's source rows have it, so nobody hovers to find how to remove. */
export const REMOVE_ICON_BUTTON =
  "inline-grid shrink-0 place-items-center rounded-sm p-0.5 text-faint hover:bg-wash hover:text-foreground focus-visible:text-foreground disabled:pointer-events-none disabled:opacity-40 max-sm:size-11";

/** "+ Add a …" as a list's last row (Extract's fields, a delivery step's
 * rows, Webhook's headers): the list's width, muted until hovered, 44px on a
 * phone. */
export const ADD_ROW_BUTTON =
  "flex w-full items-center gap-1.5 rounded-b-sm px-3 py-2 text-sm text-muted hover:bg-wash hover:text-foreground data-open:bg-wash data-open:text-foreground max-sm:min-h-11";
