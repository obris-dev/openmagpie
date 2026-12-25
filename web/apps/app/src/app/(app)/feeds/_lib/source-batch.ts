// The sources being put together in the feed drawer, as plain data and pure
// functions (the hook in use-source-batch.ts holds the state).
//
// A batch is a list of ENTRIES, each one source as the person wrote it: a
// line of a kind's box, or one Hacker News place with its words. Editing
// also holds the feed's stored sources (ORIGINALS) as a pool: each render,
// any entry that reads as a stored source claims it (see `rowsOf`), and
// saving sends a claimed source back exactly as stored (its full spec, tags
// and field map), so the server keeps its polling position. Identity is the
// source's spec, normalized the way the server normalizes it
// (parse-sources.ts), never the typed text: retyping `selfhosted` as
// `r/SelfHosted`, moving it by cut and paste, or removing it and adding it
// back is still the same source.

import type { NewSource } from "@magpie/api-utils";
import { formatCount } from "@magpie/ui";
import { SourceCheckStatusSchema, type SourceCheckRow, type SourceWire } from "@magpie/schema";

import { SOURCE_KIND, entriesOfText, parseLine } from "./parse-sources";
import { HN_LISTS, SECTION, SECTIONS, hnLabel, hnSource, type HnList, type Section } from "./source-sections";

/** The server's per-row verdicts. */
export const VERDICT = SourceCheckStatusSchema.enum;

/** Where a row lands in its section: something to fix, ready (to add, or
 * kept), or a repeat of another row. */
export const GROUP = { NEEDS_YOU: "needs-you", READY: "ready", DUPLICATE: "duplicate" } as const;
export type Group = (typeof GROUP)[keyof typeof GROUP];

/** A stored source and the key of the spec it reads as in the drawer (what
 * an entry is matched against). */
export type Original = { source: SourceWire; key: string };

/** One source as written. `value` is the typed entry (a box line, or a
 * Hacker News place's words); `lineNo` is its line in the box (-1 for
 * Hacker News). `loadedFrom` is the stored source's id for an entry loaded
 * from the feed: only a preference when two entries read as the same source
 * (the line as it was stays the kept one), never what makes it kept. */
export type Entry = {
  id: number;
  section: Section;
  value: string;
  lineNo: number;
  list?: HnList;
  loadedFrom?: string;
};

/** An entry as the results show it. */
export type BatchRow = {
  id: number;
  section: Section;
  lineNo: number;
  /** How it reads: the typed entry, or "Show HN: rust" for Hacker News. */
  line: string;
  list?: HnList;
  source?: NewSource;
  problem?: string;
  verdict?: SourceCheckRow;
  /** The source the feed already has, unchanged by the edit. */
  kept?: Original;
  /** For a repeat: the line it repeats (1-based), when it has one. */
  repeatsLine?: number;
};

/** A spec as a stable string: keys sorted, so the same spec is the same key
 * whatever order it was built in. */
export function specKey(spec: NewSource["spec"]): string {
  const sorted = Object.fromEntries(Object.entries(spec).sort(([a], [b]) => a.localeCompare(b)));
  return JSON.stringify(sorted);
}

/** What an entry reads as: its source, or why it isn't one. */
export function readEntry(entry: Entry): { source: NewSource } | { problem: string } {
  if (entry.section === SECTION.HN) {
    const read = hnSource(entry.list ?? HN_LISTS.NEW, entry.value);
    return typeof read === "string" ? { problem: read } : { source: read };
  }
  const box = SECTIONS[entry.section].box;
  if (!box) return { problem: "Not recognized" };
  const read = parseLine(entry.value, box.as);
  return "source" in read ? { source: read.source } : { problem: read.problem };
}

function keyOf(entry: Entry): string | null {
  const read = readEntry(entry);
  return "source" in read ? specKey(read.source.spec) : null;
}

// Entry ids are only for keeping rows apart in the UI; they never leave it.
let lastId = 0;
export function nextId(): number {
  lastId += 1;
  return lastId;
}

/** A feed's source as an entry, or null when no section can show it (a
 * plugin kind, or a Product Hunt source for every topic). */
function entryOf(source: SourceWire): Omit<Entry, "id" | "lineNo" | "loadedFrom"> | null {
  const spec = source.spec as Record<string, unknown>;
  const text = (field: string) => (typeof spec[field] === "string" ? (spec[field] as string) : "");
  switch (spec.kind) {
    case SOURCE_KIND.REDDIT:
      return { section: SECTION.REDDIT, value: text("subreddit") };
    case SOURCE_KIND.RSS:
      return { section: SECTION.RSS, value: text("url") };
    case SOURCE_KIND.YOUTUBE:
      return { section: SECTION.YOUTUBE, value: text("query") };
    case SOURCE_KIND.PRODUCT_HUNT:
      return text("topic") ? { section: SECTION.PRODUCT_HUNT, value: text("topic") } : null;
    case SOURCE_KIND.X:
      return { section: SECTION.X, value: text("query") };
    case SOURCE_KIND.HN_FEED:
      return { section: SECTION.HN, list: (text("feed") || HN_LISTS.NEW) as HnList, value: text("query") };
    case SOURCE_KIND.HN_COMMENT:
      return { section: SECTION.HN, list: HN_LISTS.COMMENTS, value: text("query") };
    default:
      return null;
  }
}

/** A batch as editing starts it: every source the feed has as an entry,
 * each box's text, the stored sources those entries read as (the pool rows
 * claim from), and the sources no section can show (kept as they are). */
export function loadBatch(sources: SourceWire[]): {
  sections: Section[];
  texts: Partial<Record<Section, string>>;
  entries: Entry[];
  originals: Original[];
  others: SourceWire[];
} {
  const sections: Section[] = [];
  const lines: Partial<Record<Section, string[]>> = {};
  const entries: Entry[] = [];
  const originals: Original[] = [];
  const others: SourceWire[] = [];
  for (const source of sources) {
    const shape = entryOf(source);
    if (!shape || (shape.section !== SECTION.HN && !shape.value)) {
      others.push(source);
      continue;
    }
    const sectionLines = (lines[shape.section] ??= []);
    const entry: Entry = {
      ...shape,
      id: nextId(),
      lineNo: shape.section === SECTION.HN ? -1 : sectionLines.length,
    };
    const key = keyOf(entry);
    if (key === null) {
      others.push(source);
      continue;
    }
    if (shape.section !== SECTION.HN) sectionLines.push(shape.value);
    if (!sections.includes(shape.section)) sections.push(shape.section);
    entries.push({ ...entry, loadedFrom: source.id });
    originals.push({ source, key });
  }
  const texts = Object.fromEntries(Object.entries(lines).map(([section, list]) => [section, list.join("\n")]));
  return { sections, texts, entries, originals, others };
}

/** A box's entries after its text changed, keeping each one's id (and where
 * it was loaded from) where it can: the same entry on the same line, then the
 * same entry anywhere. Anything else is new; whether it is a stored source is
 * `rowsOf`'s call, by what it reads as. */
export function reconcile(section: Section, text: string, before: Entry[]): Entry[] {
  const box = SECTIONS[section].box;
  if (!box) return before;
  const parsed = entriesOfText(text, box.as, box.comments);
  const pool = before.filter((entry) => entry.section === section);
  const claimed = new Set<number>();
  const take = (match: (entry: Entry) => boolean) => {
    const found = pool.find((entry) => !claimed.has(entry.id) && match(entry));
    if (found) claimed.add(found.id);
    return found;
  };
  const placed = parsed.map(({ lineNo, value }) => ({ lineNo, value, match: undefined as Entry | undefined }));
  for (const item of placed) item.match = take((entry) => entry.value === item.value && entry.lineNo === item.lineNo);
  for (const item of placed) item.match ??= take((entry) => entry.value === item.value);
  return placed.map(({ lineNo, value, match }) =>
    match ? { ...match, lineNo, value } : { id: nextId(), section, value, lineNo },
  );
}

/** Which entries are stored sources: each claims one stored source that
 * reads the same (same key), first an entry claiming the one it was loaded
 * from, then any other entry, in order. Two stored sources the drawer reads
 * alike (an RSS feed stored twice under different names) are claimed one
 * each; an entry left with nothing to claim is new. */
function claims(ordered: Entry[], keys: Map<number, string | null>, originals: Original[]): Map<number, Original> {
  const free = new Map<string, Original[]>();
  for (const original of originals) {
    const queue = free.get(original.key) ?? [];
    queue.push(original);
    free.set(original.key, queue);
  }
  const claimed = new Map<number, Original>();
  const claim = (entry: Entry, pick: (queue: Original[]) => number) => {
    const key = keys.get(entry.id);
    const queue = key ? free.get(key) : undefined;
    const at = queue ? pick(queue) : -1;
    if (queue && at >= 0) claimed.set(entry.id, queue.splice(at, 1)[0] as Original);
  };
  for (const entry of ordered) {
    if (entry.loadedFrom) claim(entry, (queue) => queue.findIndex((one) => one.source.id === entry.loadedFrom));
  }
  for (const entry of ordered) {
    if (!claimed.has(entry.id)) claim(entry, (queue) => (queue.length ? 0 : -1));
  }
  return claimed;
}

/** The batch's rows, in section order. A row is KEPT when it claims a
 * stored source (`claims`); a new row takes the server's verdict for its
 * spec (from `verdicts`, by spec key) once it has one. A new row is a repeat
 * when an earlier row, or any kept row, is the same source. */
export function rowsOf(
  sections: Section[],
  entries: Entry[],
  verdicts: Map<string, SourceCheckRow>,
  originals: Original[] = [],
): BatchRow[] {
  const ordered = sections.flatMap((section) => entries.filter((entry) => entry.section === section));
  const keys = new Map(ordered.map((entry) => [entry.id, keyOf(entry)]));
  const kept = claims(ordered, keys, originals);
  const keptKeys = new Map<string, Entry>();
  for (const entry of ordered) {
    const original = kept.get(entry.id);
    if (original) keptKeys.set(original.key, entry);
  }
  const seen = new Map<string, Entry>();
  return ordered.map((entry): BatchRow => {
    const read = readEntry(entry);
    const base: BatchRow = {
      id: entry.id,
      section: entry.section,
      lineNo: entry.lineNo,
      list: entry.list,
      line: entry.section === SECTION.HN ? hnLabel(entry.list ?? HN_LISTS.NEW, entry.value) : entry.value,
    };
    if (!("source" in read)) return { ...base, problem: read.problem };
    const key = specKey(read.source.spec);
    const original = kept.get(entry.id);
    if (original) return { ...base, source: read.source, kept: original };
    const first = seen.get(key) ?? keptKeys.get(key);
    seen.set(key, seen.get(key) ?? entry);
    if (first) {
      const repeat: SourceCheckRow = { index: -1, status: VERDICT.duplicate, display: "", error: "" };
      return { ...base, source: read.source, verdict: repeat, repeatsLine: first.lineNo >= 0 ? first.lineNo + 1 : undefined };
    }
    return { ...base, source: read.source, verdict: verdicts.get(key) };
  });
}

/** Where a row goes. Kept rows, and new ones not checked yet, are ready. */
export function groupOf(row: BatchRow): Group {
  if (row.problem || row.verdict?.status === VERDICT.invalid) return GROUP.NEEDS_YOU;
  if (row.verdict?.status === VERDICT.duplicate) return GROUP.DUPLICATE;
  return GROUP.READY;
}

/** A new row with no answer from the server yet. */
export function isUnchecked(row: BatchRow): boolean {
  return Boolean(row.source && !row.kept && !row.verdict);
}

/** The specs the server hasn't answered yet, once each. */
export function uncheckedSources(rows: BatchRow[]): NewSource[] {
  const out = new Map<string, NewSource>();
  for (const row of rows) {
    if (isUnchecked(row) && row.source) out.set(specKey(row.source.spec), row.source);
  }
  return [...out.values()];
}

/** Whether the batch can be saved: nothing needs a decision, and every new
 * row has been checked. */
export function canSave(rows: BatchRow[]): boolean {
  return rows.every((row) => groupOf(row) !== GROUP.NEEDS_YOU && !isUnchecked(row));
}

/** A stored source as the server takes it back, unchanged. */
function asInput(source: SourceWire): NewSource {
  return { spec: source.spec as NewSource["spec"], meta: source.meta ?? {}, field_map: source.field_map ?? {} };
}

/** What saving sends: kept sources first, exactly as stored (so a new row
 * that is the same source can never replace one's tags), then the new ones,
 * collecting from `start` (`last_event_at`; null for now), then the sources
 * no section shows. */
export function sourcesOf(rows: BatchRow[], others: SourceWire[], start: string | null = null): NewSource[] {
  const kept = rows.flatMap((row) => (row.kept ? [asInput(row.kept.source)] : []));
  const added = rows.flatMap((row) =>
    !row.kept && row.source && groupOf(row) === GROUP.READY
      ? [start ? { ...row.source, last_event_at: start } : row.source]
      : [],
  );
  return [...kept, ...added, ...others.map(asInput)];
}

/** What an edit changes: new sources, and the feed's sources no longer in
 * the batch (saving removes them). */
export function changesOf(rows: BatchRow[], originals: Original[]): { added: number; removed: number } {
  const keptIds = new Set(rows.flatMap((row) => (row.kept ? [row.kept.source.id] : [])));
  return {
    added: rows.filter((row) => !row.kept && row.source && groupOf(row) === GROUP.READY).length,
    removed: originals.filter((original) => !keptIds.has(original.source.id)).length,
  };
}

/** Why the batch's add button is off: rows still waiting on a decision. */
export function pendingNote(pending: number): string {
  return `${formatCount(pending)} ${pending === 1 ? "source needs" : "sources need"} your attention`;
}
