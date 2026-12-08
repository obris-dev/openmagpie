/** A list row that is itself a link (DESIGN.md, "Accent": a row that is the
 * link tints, it doesn't underline): while its link is hovered, it tints
 * with a soft wash behind its content, a little wider than its column and
 * inside its hairlines, so the text and lines don't move. Its link carries
 * `ROW_LINK` and `data-row-link`; hovering something else clickable in the
 * row (a title that leaves the app, a count) doesn't tint it. */
export const LINK_ROW =
  "group relative isolate before:absolute before:inset-y-1 before:-inset-x-3 before:-z-10 before:rounded-sm before:content-[''] first:before:-top-3 has-[[data-row-link]:hover]:before:bg-wash/60";

/** The link stretched over a `LINK_ROW`: its `::after` covers the tinted
 * area, above the row's own content (positioned items, like a meta line's),
 * with the focus ring drawn round the row. Anything else clickable in the
 * row sits above it (`relative z-20`). */
export const ROW_LINK =
  "after:absolute after:inset-y-1 after:-inset-x-3 after:z-10 after:rounded-sm after:content-[''] group-first:after:-top-3 focus-visible:outline-none focus-visible:after:outline-2 focus-visible:after:outline-focus";
