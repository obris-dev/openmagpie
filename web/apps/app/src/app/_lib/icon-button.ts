/** The two small icon buttons the app's rows use (DESIGN.md, "Radius" and
 * "Focus": 6px corners, the global focus ring, no focus styling of their
 * own), each 44px on a phone. A row's own control (its ⋯ menu, a pencil):
 * muted, as the lists' row menus are. */
export const ROW_ICON_BUTTON =
  "inline-grid shrink-0 place-items-center rounded-sm p-1 text-muted hover:bg-wash hover:text-foreground data-open:bg-wash disabled:pointer-events-none disabled:opacity-40 max-sm:size-11";

/** A row's remove ×: always visible, faint until hovered or focused, as the
 * feed form's source rows have it, so nobody hovers to find how to remove. */
export const REMOVE_ICON_BUTTON =
  "inline-grid shrink-0 place-items-center rounded-sm p-0.5 text-faint hover:bg-wash hover:text-foreground focus-visible:text-foreground disabled:pointer-events-none disabled:opacity-40 max-sm:size-11";
