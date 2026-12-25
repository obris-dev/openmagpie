"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { FAILURE, RESULT, feedActions, type NewSource } from "@magpie/api-utils";
import type { SourceCheckRow, SourceWire } from "@magpie/schema";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { withoutEntry } from "./parse-sources";
import {
  GROUP,
  VERDICT,
  nextId,
  changesOf,
  groupOf,
  isUnchecked,
  loadBatch,
  reconcile,
  rowsOf,
  sourcesOf,
  specKey,
  uncheckedSources,
  type BatchRow,
  type Entry,
  type Original,
} from "./source-batch";
import { HN_LISTS, HN_LIST_LABEL, SECTION, SECTIONS, type HnList, type Section } from "./source-sections";

export { GROUP, VERDICT, canSave, groupOf, type BatchRow, type Group } from "./source-batch";

// How long typing pauses before the server checks what's new.
const CHECK_DELAY_MS = 400;

/** When the sources' check didn't answer (with Retry). */
const SOURCES_UNCHECKED = "Couldn't check the sources.";

/** What the person has written: the kinds in use (in order), each box's
 * text, and the entries read from them (plus Hacker News's, which have no
 * box). */
type Draft = { sections: Section[]; texts: Partial<Record<Section, string>>; entries: Entry[] };
/** The last removal, for one undo: what to say ("Reddit removed.") and the
 * draft from just before it, so undo puts everything back where it was. Any
 * other change drops it. */
type Removed = { note: string; before: Draft };

const EMPTY_DRAFT: Draft = { sections: [], texts: {}, entries: [] };

function hnEntry(list: HnList, value = ""): Entry {
  return { id: nextId(), section: SECTION.HN, list, value, lineNo: -1 };
}

function withSection(sections: Section[], section: Section): Section[] {
  return sections.includes(section) ? sections : [...sections, section];
}

/** A box's new text, with its entries matched up again (see `reconcile`). */
function withText(draft: Draft, section: Section, text: string): Draft {
  const others = draft.entries.filter((entry) => entry.section !== section);
  return {
    sections: withSection(draft.sections, section),
    texts: { ...draft.texts, [section]: text },
    entries: [...others, ...reconcile(section, text, draft.entries)],
  };
}

/** The sources being put together in the feed drawer (see source-batch.ts
 * for the model): a section per kind, the server checking each new source
 * once typing pauses, and, when editing, every source the feed has loaded
 * (`load`) so saving replaces the feed's set with the batch. */
export function useSourceBatch() {
  const [draft, setDraft] = useState<Draft>(EMPTY_DRAFT);
  const [originals, setOriginals] = useState<Original[]>([]);
  const [others, setOthers] = useState<SourceWire[]>([]);
  const [editing, setEditing] = useState(false);
  const [removed, setRemoved] = useState<Removed | null>(null);
  // The server's answer for every source it has checked, by spec.
  const [verdicts, setVerdicts] = useState<Map<string, SourceCheckRow>>(() => new Map());
  const [failed, setFailed] = useState<{ signature: string; message: string } | null>(null);

  const rows = useMemo(() => rowsOf(draft.sections, draft.entries, verdicts, originals), [draft, verdicts, originals]);
  const unchecked = useMemo(() => uncheckedSources(rows), [rows]);
  const signature = useMemo(() => JSON.stringify(unchecked.map((source) => specKey(source.spec))), [unchecked]);

  const check = useCallback(async (forSignature: string, sources: NewSource[]): Promise<Map<string, SourceCheckRow> | null> => {
    const res = await feedActions.checkSources(sources);
    if (redirectIfUnauthenticated(res)) return null;
    if (res.status !== RESULT.OK) {
      // What the server refused, in its words; else that the check didn't answer.
      const refused = res.reason === FAILURE.REFUSED && (res.httpStatus ?? 500) < 500;
      setFailed({ signature: forSignature, message: refused ? res.message : SOURCES_UNCHECKED });
      return null;
    }
    const answered = new Map<string, SourceCheckRow>();
    for (const verdict of res.data.rows ?? []) {
      const source = sources[verdict.index];
      // A server "duplicate" only means a repeat within THIS request, and
      // verdicts are kept by spec: cached, it would outlive the row it
      // repeats. Repeats are found locally (`rowsOf`), so take it as new.
      const lasting = verdict.status === VERDICT.duplicate ? { ...verdict, status: VERDICT.new } : verdict;
      if (source) answered.set(specKey(source.spec), lasting);
    }
    setVerdicts((before) => new Map([...before, ...answered]));
    return answered;
  }, []);

  const waiting = unchecked.length > 0 && failed?.signature !== signature;

  // Check what's new once typing pauses.
  useEffect(() => {
    if (!waiting) return;
    const timer = setTimeout(() => void check(signature, unchecked), CHECK_DELAY_MS);
    return () => clearTimeout(timer);
  }, [waiting, signature, unchecked, check]);

  /** The rows with every new source checked (checking now if any isn't), or
   * null when the check can't run. */
  async function ready(): Promise<BatchRow[] | null> {
    if (unchecked.length === 0) return rows;
    const answered = await check(signature, unchecked);
    return answered && rowsOf(draft.sections, draft.entries, new Map([...verdicts, ...answered]), originals);
  }

  /** Start from a feed's sources (editing). Stable, so an effect can call it. */
  const load = useCallback((feedSources: SourceWire[]) => {
    const loaded = loadBatch(feedSources);
    setDraft({ sections: loaded.sections, texts: loaded.texts, entries: loaded.entries });
    setOriginals(loaded.originals);
    setOthers(loaded.others);
    setEditing(true);
  }, []);

  function update(change: (before: Draft) => Draft) {
    setRemoved(null);
    setDraft(change);
  }

  const changes = changesOf(rows, originals);

  return {
    sections: draft.sections,
    texts: draft.texts,
    /** Hacker News's places and their words, in the order written. */
    hn: draft.entries.filter((entry) => entry.section === SECTION.HN),
    rows,
    /** Sources the feed has that no section shows; saved unchanged. */
    others,
    editing,
    load,
    /** What the last removal took ("Reddit removed."), while it can be undone. */
    removed: removed?.note ?? null,
    failed: failed?.signature === signature ? failed.message : "",
    /** Rows waiting on a decision: nothing is saved until there are none. */
    pending: rows.filter((row) => groupOf(row) === GROUP.NEEDS_YOU).length,
    /** Editing: new sources, and the feed's sources saving would remove. */
    added: changes.added,
    dropped: changes.removed,
    /** Whether a section has a new source the server hasn't answered yet. */
    checkingIn: (section: Section) => waiting && rows.some((row) => row.section === section && isUnchecked(row)),
    /** Check again after a failed check. */
    retry: () => setFailed(null),
    ready,
    sourcesOf: (checked: BatchRow[], start: string | null = null) => sourcesOf(checked, others, start),
    setText: (section: Section, text: string) => update((before) => withText(before, section, text)),
    /** Open a section (empty) for a kind. */
    addSection: (section: Section) => update((before) => ({ ...before, sections: withSection(before.sections, section) })),
    /** Add one source: a line to a kind's box, an HN list, or (a line for
     * Hacker News) a comment search. */
    addEntry: (section: Section, entry: { line: string } | { list: HnList }) =>
      update((before) => {
        if (section !== SECTION.HN && "line" in entry) {
          const text = (before.texts[section] ?? "").replace(/\s+$/, "");
          return withText(before, section, text ? `${text}\n${entry.line}` : entry.line);
        }
        const list: HnList = "list" in entry ? entry.list : HN_LISTS.COMMENTS;
        const value = "line" in entry ? entry.line : "";
        const exists = before.entries.some(
          (one) => one.section === SECTION.HN && one.list === list && one.value.trim() === value,
        );
        return {
          ...before,
          sections: withSection(before.sections, SECTION.HN),
          entries: exists ? before.entries : [...before.entries, hnEntry(list, value)],
        };
      }),
    /** Collect from a place on Hacker News, or stop: dropping its searches,
     * which one undo brings back. */
    toggleHn: (list: HnList) => {
      const mine = (entry: Entry) => entry.section === SECTION.HN && entry.list === list;
      const current = draft.entries.filter(mine);
      if (current.length === 0) {
        update((before) => ({ ...before, entries: [...before.entries, hnEntry(list)] }));
        return;
      }
      setDraft({ ...draft, entries: draft.entries.filter((entry) => !mine(entry)) });
      // Only searches are worth an undo: an empty place is one click back
      // (ticked again, it reads as its stored source and claims it).
      const searched = current.some((entry) => entry.value.trim());
      setRemoved(searched ? { note: `${HN_LIST_LABEL[list]} removed from Hacker News.`, before: draft } : null);
    },
    /** Another set of words for a place on Hacker News. */
    addHnSearch: (list: HnList) =>
      update((before) => ({ ...before, entries: [...before.entries, hnEntry(list)] })),
    setHnQuery: (id: number, value: string) =>
      update((before) => ({
        ...before,
        entries: before.entries.map((entry) => (entry.id === id ? { ...entry, value } : entry)),
      })),
    /** Take a row out: its entry from its box's text (or a Hacker News
     * search). */
    remove: (row: Pick<BatchRow, "id">) =>
      update((before) => {
        const entry = before.entries.find((one) => one.id === row.id);
        if (!entry) return before;
        const box = SECTIONS[entry.section].box;
        if (!box) return { ...before, entries: before.entries.filter((one) => one.id !== entry.id) };
        const text = withoutEntry(before.texts[entry.section] ?? "", entry.lineNo, entry.value, box.as);
        return withText(before, entry.section, text);
      }),
    /** Put `line` where a row's entry was (a fixed address). */
    replace: (row: Pick<BatchRow, "id">, line: string) =>
      update((before) => {
        const entry = before.entries.find((one) => one.id === row.id);
        if (!entry || !SECTIONS[entry.section].box) return before;
        const lines = (before.texts[entry.section] ?? "").split("\n");
        if (lines[entry.lineNo]?.trim() !== entry.value) return before;
        lines[entry.lineNo] = line;
        return withText(before, entry.section, lines.join("\n"));
      }),
    /** Drop a whole kind, kept for one undo. */
    removeSection: (section: Section) => {
      setRemoved({ note: `${SECTIONS[section].label} removed.`, before: draft });
      setDraft({
        sections: draft.sections.filter((one) => one !== section),
        texts: { ...draft.texts, [section]: "" },
        entries: draft.entries.filter((entry) => entry.section !== section),
      });
    },
    /** Put back what the last removal took, where it was. */
    undoRemove: () => {
      if (!removed) return;
      setDraft(removed.before);
      setRemoved(null);
    },
  };
}

export type SourceBatch = ReturnType<typeof useSourceBatch>;
