"use client";

import { useRef, useState } from "react";
import { RESULT, feedActions, type NewSource } from "@magpie/api-utils";
import type { SourceCheckRow } from "@magpie/schema";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { ADD_AS, parseLines, parseOpml, parseTags, type AddAs, type ParsedLine } from "./parse-sources";

/** The server's verdicts, as const so components compare without literals. */
export const VERDICT = { NEW: "new", EXISTS: "exists", DUPLICATE: "duplicate", INVALID: "invalid" } as const;

/** One row of the preview: what was typed (or imported), the source it reads
 * as or why it doesn't, and the server's verdict once checked. */
export type BatchRow = {
  key: number;
  line: string;
  source?: NewSource;
  problem?: string;
  verdict?: SourceCheckRow;
};

export type BatchCounts = { toAdd: number; exists: number; duplicate: number; blocked: number };

/** A batch of sources being put together: a paste read a chosen way, an
 * optional OPML import, shared tags, and the preview the server checked.
 * `feedId` checks against that feed (what it already has); without one (a
 * new feed) only the rows themselves are checked. */
export function useSourceBatch(feedId?: string) {
  const [text, setTextState] = useState("");
  const [addAs, setAddAsState] = useState<AddAs>(ADD_AS.AUTO);
  const [tags, setTagsState] = useState("");
  const [opml, setOpml] = useState<{ name: string; sources: NewSource[] } | null>(null);
  const [rows, setRows] = useState<BatchRow[]>([]);
  const [dirty, setDirty] = useState(false);
  const [checking, setChecking] = useState(false);
  const [failed, setFailed] = useState("");
  const nextKey = useRef(0);

  const tagsRead = parseTags(tags);
  const tagsProblem = "problem" in tagsRead ? tagsRead.problem : "";

  function changed<T>(set: (value: T) => void) {
    return (value: T) => {
      set(value);
      setDirty(true);
    };
  }

  /** Ask the server about `next` (only the rows that read as a source) and
   * keep its verdicts on them. */
  async function check(next: BatchRow[]): Promise<BatchRow[] | null> {
    const sendable = next.filter((row) => row.source);
    setRows(next);
    if (sendable.length === 0) return next;
    setChecking(true);
    setFailed("");
    const sources = sendable.map((row) => row.source as NewSource);
    const res = feedId
      ? await feedActions.addSources(feedId, sources, { dryRun: true })
      : await feedActions.checkSources(sources);
    setChecking(false);
    if (redirectIfUnauthenticated(res)) return null;
    if (res.status !== RESULT.OK) {
      setFailed(res.message);
      return null;
    }
    const verdicts = res.data.rows ?? [];
    const checked = next.map((row) => {
      const at = sendable.indexOf(row);
      return at < 0 ? row : { ...row, verdict: verdicts.find((verdict) => verdict.index === at) };
    });
    setRows(checked);
    return checked;
  }

  function withTags(source: NewSource, shared: Record<string, string>): NewSource {
    return Object.keys(shared).length ? { ...source, meta: { ...source.meta, ...shared } } : source;
  }

  function toRow(parsed: ParsedLine, shared: Record<string, string>): BatchRow {
    const key = nextKey.current++;
    return "source" in parsed
      ? { key, line: parsed.line, source: withTags(parsed.source, shared) }
      : { key, line: parsed.line, problem: parsed.problem };
  }

  /** Read the paste and the import again and check them. Null if the check
   * couldn't run (the reason is `failed`), else the checked rows. */
  async function preview(): Promise<BatchRow[] | null> {
    if (tagsProblem) return null;
    const shared = "tags" in tagsRead ? tagsRead.tags : {};
    const imported = (opml?.sources ?? []).map((source) => ({ line: String(source.spec.url), source }));
    const next = [...parseLines(text, addAs), ...imported].map((parsed) => toRow(parsed, shared));
    setDirty(false);
    return check(next);
  }

  /** The rows to act on: checked as they stand, or previewed first when the
   * paste changed since. */
  async function ready(): Promise<BatchRow[] | null> {
    return dirty ? preview() : rows;
  }

  async function opmlFile(file: File | null) {
    if (!file) {
      setOpml(null);
    } else {
      setOpml({ name: file.name, sources: parseOpml(await file.text()) });
    }
    setDirty(true);
  }

  const counts = countOf(rows);
  return {
    text,
    setText: changed(setTextState),
    addAs,
    setAddAs: changed(setAddAsState),
    tags,
    setTags: changed(setTagsState),
    tagsProblem,
    opml,
    opmlFile,
    rows,
    dirty,
    checking,
    failed,
    counts,
    preview,
    ready,
    /** Drop a row from the batch (checked again, since repeats can change). */
    remove: (key: number) => void check(rows.filter((row) => row.key !== key)),
    /** Read one unrecognized line as a given kind. */
    readAs: (key: number, as: AddAs) => {
      const shared = "tags" in tagsRead ? tagsRead.tags : {};
      void check(
        rows.map((row) => {
          const reread = row.key === key ? parseLines(row.line, as)[0] : undefined;
          return reread ? { ...toRow(reread, shared), key: row.key } : row;
        }),
      );
    },
    reset: () => {
      setTextState("");
      setTagsState("");
      setOpml(null);
      setRows([]);
      setDirty(false);
      setFailed("");
    },
  };
}

export type SourceBatch = ReturnType<typeof useSourceBatch>;

/** What a batch would do: added, skipped (on the feed already, or repeated),
 * and blocked (unrecognized or refused: the batch can't go until they're
 * fixed or removed). */
export function countOf(rows: BatchRow[]): BatchCounts {
  const counts: BatchCounts = { toAdd: 0, exists: 0, duplicate: 0, blocked: 0 };
  for (const row of rows) {
    const status = row.verdict?.status;
    if (status === VERDICT.NEW) counts.toAdd += 1;
    else if (status === VERDICT.EXISTS) counts.exists += 1;
    else if (status === VERDICT.DUPLICATE) counts.duplicate += 1;
    else counts.blocked += 1;
  }
  return counts;
}

/** The sources a checked batch adds (its new rows). */
export function sourcesToAdd(rows: BatchRow[]): NewSource[] {
  return rows.filter((row) => row.verdict?.status === VERDICT.NEW && row.source).map((row) => row.source as NewSource);
}
