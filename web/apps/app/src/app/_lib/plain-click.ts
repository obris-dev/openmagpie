/** A plain left click, the one a link handles in place (a tab switched, a
 * run's drawer opened). A middle click or a modifier key (new tab, new
 * window, download) is left to the browser, so every in-place link still
 * opens where the reader asked. */
export function isPlainClick(event: Pick<MouseEvent, "button" | "metaKey" | "ctrlKey" | "shiftKey" | "altKey">): boolean {
  return event.button === 0 && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey;
}
