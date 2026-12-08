/** A hit area at least 24px square (WCAG 2.5.8, the AA minimum) for a small
 * link set in a line of text, like a step's counts (DESIGN.md, "Touch
 * targets"): an invisible `::before` centered on the link, so its text and
 * the layout don't move. Not 44px: on lines that wrap, an area that tall
 * would cover the line above and the text around it. Controls (tabs, header
 * buttons, menu items) are 44px on a phone by their own size instead. The
 * link becomes `relative` (the area's anchor); give it a z-index when it
 * sits over another link (a count over its row's stretched link). */
export const TOUCH_TARGET =
  "relative before:absolute before:top-1/2 before:left-1/2 before:size-full before:min-h-6 before:min-w-6 before:-translate-x-1/2 before:-translate-y-1/2 before:content-['']";
