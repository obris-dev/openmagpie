let rowCount = 0;
/** A key for a new row in any list in a form (for React; never sent),
 * one count for every list so no two rows on a page share one. */
export function nextRowKey(prefix: string): string {
  rowCount += 1;
  return `${prefix}-${rowCount}`;
}
