/** A list row that is itself a link (DESIGN.md, "Accent": a row that is the
 * link tints, it doesn't underline): while its link is hovered, it tints
 * with a soft wash behind its content, a little wider than its column and
 * inside its hairlines, so the text and lines don't move. Its link carries
 * `ROW_LINK` and `data-row-link`; hovering something else clickable in the
 * row (a title that leaves the app, a count) doesn't tint it. */
export const LINK_ROW =
  "group relative isolate before:absolute before:inset-y-1 before:-inset-x-3 before:-z-10 before:rounded-sm before:content-[''] first:before:-top-3 has-[[data-row-link]:hover]:before:bg-wash/60";

/** The selected row of such a list (the run being read, in its journey): the
 * same tint, held, on a row that isn't a link (you're already there). */
export const SELECTED_ROW =
  "relative isolate before:absolute before:inset-y-1 before:-inset-x-3 before:-z-10 before:rounded-sm before:bg-wash/60 before:content-[''] first:before:-top-3";

/** The link stretched over a `LINK_ROW`: its `::after` covers the tinted
 * area, above the row's own content (positioned items, like a meta line's),
 * with the focus ring drawn round the row. Anything else clickable in the
 * row sits above it (`ABOVE_ROW_LINK`). */
export const ROW_LINK =
  "after:absolute after:inset-y-1 after:-inset-x-3 after:z-10 after:rounded-sm after:content-[''] group-first:after:-top-3 focus-visible:outline-none focus-visible:after:outline-2 focus-visible:after:outline-focus";

/** The mark a row's link carries: `LINK_ROW` tints only while this link is
 * hovered (`has-[[data-row-link]:hover]`), not while something else in the
 * row is. Spread it on the link. */
export const ROW_LINK_ATTR = { "data-row-link": true } as const;

/** Finds the row's link by its mark (`ROW_LINK_ATTR`). */
export const ROW_LINK_SELECTOR = "[data-row-link]";

/** A row a refusal points at (the steps in a refused move's way): the danger
 * wash, over the hover tint while it shows. */
export const REFUSED_ROW = "before:bg-danger-wash!";

/** The mark on something in a `LINK_ROW` that's its own control though it
 * isn't a button (the line that adds a step): a press on it never drags the
 * row. Spread it on the element. */
export const ROW_CONTROL_ATTR = { "data-row-control": true } as const;
export const ROW_CONTROL_SELECTOR = "[data-row-control]";

/** For anything else clickable in a `LINK_ROW` (a title that leaves the app,
 * a count, a "+N more"): above the row's stretched link (its `z-10`), so it
 * takes its own clicks. */
export const ABOVE_ROW_LINK = "relative z-20";
