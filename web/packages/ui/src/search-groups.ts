/** Searching a grouped list (a picker's choices under headings: "The post",
 * "Step 1 | Extract"): words that match a heading keep its whole group, so
 * "step 1" or "extract" shows everything under it; otherwise only the items
 * whose own text matches, still under their heading. One rule for every
 * grouped picker (DESIGN.md, "Fields"). */

export type SearchGroup<T> = { heading: string; items: T[] };

/** Whether `text` holds every word of `query`, ignoring case. An empty query
 * matches everything. */
export function matchesWords(text: string, query: string): boolean {
  const lower = text.toLowerCase();
  return query
    .toLowerCase()
    .split(/\s+/)
    .filter(Boolean)
    .every((word) => lower.includes(word));
}

/** `groups` narrowed by `query`: a group whose heading matches whole, else
 * its items whose `itemText` matches; groups left empty are dropped. */
export function searchGroups<T>(groups: SearchGroup<T>[], query: string, itemText: (item: T) => string): SearchGroup<T>[] {
  if (!query.trim()) return groups;
  return groups
    .map((group) =>
      matchesWords(group.heading, query) ? group : { ...group, items: group.items.filter((item) => matchesWords(itemText(item), query)) },
    )
    .filter((group) => group.items.length > 0);
}

/** `text` cut into runs, each marked when it's one of `query`'s words, for
 * showing what matched in bold. */
export function matchRuns(text: string, query: string): { text: string; match: boolean }[] {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  if (!words.length) return [{ text, match: false }];
  const marked = Array.from({ length: text.length }, () => false);
  const lower = text.toLowerCase();
  for (const word of words) {
    for (let at = lower.indexOf(word); at >= 0; at = lower.indexOf(word, at + word.length)) {
      for (let i = at; i < at + word.length; i += 1) marked[i] = true;
    }
  }
  const runs: { text: string; match: boolean }[] = [];
  [...text].forEach((char, i) => {
    const last = runs.at(-1);
    if (last && last.match === marked[i]) last.text += char;
    else runs.push({ text: char, match: marked[i]! });
  });
  return runs;
}
