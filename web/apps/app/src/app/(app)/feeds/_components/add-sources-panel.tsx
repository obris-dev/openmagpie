"use client";

import { useEffect, useRef, useState, type CSSProperties } from "react";
import {
  ArrowTopRightOnSquareIcon,
  CheckCircleIcon,
  ChevronRightIcon,
  ExclamationTriangleIcon,
  MinusCircleIcon,
  XMarkIcon,
} from "@heroicons/react/20/solid";
import { Checkbox, Input, Spinner, Textarea, formatCount } from "@magpie/ui";

import {
  HN_LISTS,
  HN_LIST_DESCRIPTION,
  HN_LIST_LABEL,
  SECTION,
  SECTIONS,
  fixFor,
  withoutScheme,
  type HnList,
  type Section,
  type Suggestion,
} from "../_lib/source-sections";
import { GROUP, groupOf, type BatchRow, type Group, type SourceBatch } from "../_lib/use-source-batch";
import { useSourceKinds } from "../_lib/use-source-kinds";
import { AddSourceCombobox } from "./add-source-combobox";

// The search syntax Hacker News's search (Algolia) takes: phrases in quotes,
// a leading minus to leave a word out.
const HN_SEARCH_SYNTAX_URL = "https://www.algolia.com/doc/api-reference/api-parameters/advancedSyntax/";


// A section's box and its results share one height, sized to whichever needs
// more, from 7.5rem to an 18rem cap; past that both scroll.
const PANE_MIN_REM = 7.5;
const PANE_MAX_REM = 18;
const LINE_REM = 1.5; // a line of the box
const ROW_REM = 2; // a result row
const FIX_ROW_REM = 3.5; // a row that needs you: the line and why

function paneHeight(text: string, rows: BatchRow[], readyOpen: boolean): CSSProperties {
  const by = countByGroup(rows);
  const typed = (text.split("\n").length + 1) * LINE_REM;
  const listed =
    by[GROUP.NEEDS_YOU] * FIX_ROW_REM +
    by[GROUP.DUPLICATE] * ROW_REM +
    (by[GROUP.READY] ? ROW_REM * (readyOpen ? by[GROUP.READY] + 1 : 1) : 0) +
    0.75;
  const rem = Math.min(PANE_MAX_REM, Math.max(PANE_MIN_REM, typed, listed));
  return { "--pane": `${rem}rem` } as CSSProperties;
}

function countByGroup(rows: BatchRow[]): Record<Group, number> {
  const by: Record<Group, number> = { [GROUP.NEEDS_YOU]: 0, [GROUP.READY]: 0, [GROUP.DUPLICATE]: 0 };
  for (const row of rows) by[groupOf(row)] += 1;
  return by;
}

/** A source's name without what its section already says: "YouTube search:
 * "home server"" reads "home server", and a web address drops its
 * https://www. */
function nameOf(row: BatchRow): string {
  if (row.section === SECTION.HN) return row.line;
  const display = row.kept?.source.display || row.verdict?.display || row.line;
  return withoutScheme(display).replace(/^[^:"/]+: /, "");
}

/** Sources to add, a kind at a time: a section per kind in use, each with
 * its own box (typed or pasted, read as that kind) beside what it becomes;
 * "Add a source" brings in a kind or adds one source where it belongs. Lines
 * that need a decision come first; ready ones fold into a
 * count. The parent owns the batch (`useSourceBatch`) and the action that
 * adds it. */
export function AddSourcesPanel({ batch }: { batch: SourceBatch }) {
  const statuses = useSourceKinds();
  // Sections start open (a feed's sources are in view when editing, with
  // their remove buttons); folding one is the user's choice, remembered here.
  const [folded, setFolded] = useState<Set<Section>>(new Set());
  const setupOf = new Map(statuses.map(({ section, setup }) => [section, setup]));

  function setSectionOpen(section: Section, isOpen: boolean) {
    setFolded((before) => {
      const next = new Set(before);
      if (isOpen) next.delete(section);
      else next.add(section);
      return next;
    });
  }

  function add(suggestion: Suggestion) {
    batch.addEntry(suggestion.section, "list" in suggestion ? { list: suggestion.list } : { line: suggestion.line });
    setSectionOpen(suggestion.section, true);
  }

  return (
    <div className="space-y-4">
      {batch.failed && (
        <p role="alert" className="text-sm text-danger">
          {batch.failed}{" "}
          <button type="button" onClick={batch.retry} className="font-medium underline underline-offset-2">
            Check again
          </button>
        </p>
      )}
      {batch.sections.length === 0 && !batch.removed && (
        <p className="text-sm text-muted">No sources yet. Add one below.</p>
      )}
      {batch.sections.length > 0 && (
        <div className="divide-y divide-hairline border-b border-hairline">
          {batch.sections.map((section) => (
            <SourceSection
              key={section}
              section={section}
              batch={batch}
              setup={setupOf.get(section) ?? ""}
              open={!folded.has(section)}
              onToggle={(isOpen) => setSectionOpen(section, isOpen)}
            />
          ))}
        </div>
      )}
      {batch.others.length > 0 && (
        <p className="text-sm text-muted">
          {batch.others.length === 1 ? "1 other source" : `${formatCount(batch.others.length)} other sources`} (
          {batch.others.map((source) => source.display).join(", ")}) can&apos;t be edited here and{" "}
          {batch.others.length === 1 ? "stays" : "stay"} as {batch.others.length === 1 ? "it is" : "they are"}.
        </p>
      )}
      {batch.removed && (
        <p className="flex items-center gap-3 text-sm text-muted">
          {batch.removed}
          <button type="button" onClick={batch.undoRemove} className="font-medium text-accent hover:underline">
            Undo
          </button>
        </p>
      )}
      <AddSourceCombobox
        statuses={statuses}
        shown={batch.sections}
        onAdd={add}
        onOpenSection={(section) => {
          batch.addSection(section);
          setSectionOpen(section, true);
        }}
      />
    </div>
  );
}

function SourceSection({
  section,
  batch,
  setup,
  open,
  onToggle,
}: {
  section: Section;
  batch: SourceBatch;
  setup: string;
  open: boolean;
  onToggle: (open: boolean) => void;
}) {
  const info = SECTIONS[section];
  // Ready rows show by default, so a line typed into the box appears beside
  // it; "Hide" folds them into the count for a long list.
  const [readyOpen, setReadyOpen] = useState(true);
  const rows = batch.rows.filter((row) => row.section === section);
  const text = batch.texts[section] ?? "";
  const textId = `source-text-${section}`;
  const resultsRef = useShowNewRows(rows);

  return (
    // The section's × sits on its heading, where people look for it, but
    // outside the <summary>: a button inside one is read as part of the
    // toggle, and its click would open or close the section.
    <div className="relative">
      <details
        open={open}
        onToggle={(event) => {
          if (event.currentTarget.open !== open) onToggle(event.currentTarget.open);
        }}
        className="group/section"
        style={paneHeight(text, rows, readyOpen)}
      >
        <summary className="flex cursor-pointer list-none items-center gap-2 py-3 pr-7 text-sm [&::-webkit-details-marker]:hidden">
          <ChevronRightIcon
            aria-hidden
            className="size-4 shrink-0 text-muted transition-transform group-open/section:rotate-90 motion-reduce:transition-none"
          />
          <span className="flex-1 font-medium text-foreground">{info.label}</span>
          {batch.checkingIn(section) && <Spinner className="size-3.5 text-muted" />}
          {setup ? <Status icon="warning" label="Needs setup" /> : <StatusCounts rows={rows} />}
        </summary>

        <div className="grid gap-3 pb-4 pl-6 md:grid-cols-2 md:gap-4">
          {setup ? (
            <div className="rounded-sm border border-dashed border-edge px-4 py-3 text-sm md:col-span-2">
              <p className="font-medium text-foreground">Set up {info.label} first</p>
              <p className="mt-1 text-muted">{setup}</p>
            </div>
          ) : (
            <>
              <div className="flex min-w-0 flex-col">
                {info.box ? (
                  <>
                    <label htmlFor={textId} className="mb-1.5 block text-xs text-muted">
                      {info.box.hint}
                    </label>
                    <Textarea
                      id={textId}
                      value={text}
                      onChange={(event) => batch.setText(section, event.target.value)}
                      placeholder={info.examples.map(({ line }) => line ?? "").join("\n")}
                      spellCheck={false}
                      wrap="off"
                      data-gramm="false"
                      className="h-(--pane) resize-none font-mono"
                    />
                  </>
                ) : (
                  <HnLists batch={batch} />
                )}
              </div>
              {/* Beside a box, bottom-aligned so the results sit level with it
                  (the box has a label above); beside Hacker News's rows, as
                  tall as the rows, top to bottom. */}
              <div className={`flex min-w-0 flex-col ${section === SECTION.HN ? "" : "justify-end"}`}>
                <div
                  ref={resultsRef}
                  className={`max-h-72 overflow-y-auto rounded-sm border border-hairline text-sm md:max-h-none ${
                    section === SECTION.HN ? "md:flex-1" : "md:h-(--pane)"
                  }`}
                >
                  <Results
                    section={section}
                    rows={rows}
                    batch={batch}
                    readyOpen={readyOpen}
                    onReadyOpen={setReadyOpen}
                  />
                </div>
              </div>
            </>
          )}
        </div>
      </details>
      {/* The panel offers Undo, so one click is safe. */}
      <button
        type="button"
        onClick={() => batch.removeSection(section)}
        className="absolute top-2.5 right-0 rounded-sm p-0.5 text-faint hover:bg-wash hover:text-foreground focus-visible:text-foreground"
      >
        <span className="sr-only">Remove {info.label}</span>
        <XMarkIcon aria-hidden className="size-4" />
      </button>
    </div>
  );
}

/** A row's identity across edits: its entry's. */
function rowId(row: BatchRow): string {
  return String(row.id);
}

// How long a just-added row stays highlighted.
const NEW_ROW_FLASH_MS = 1200;

/** Bring a section's newest row into view as it's typed (or added from "Add
 * a source"): scroll the results so it shows, and flash it so the eye lands
 * there. Only rows that weren't there before count; the first render shows
 * nothing new. Returns the ref for the scrolling results box. */
function useShowNewRows(rows: BatchRow[]) {
  const box = useRef<HTMLDivElement>(null);
  const seen = useRef<Set<string> | null>(null);
  useEffect(() => {
    const ids = new Set(rows.map(rowId));
    const before = seen.current;
    seen.current = ids;
    const container = box.current;
    if (!before || !container) return;
    const added = rows.filter((row) => !before.has(rowId(row))).at(-1);
    if (!added) return;
    const row = container.querySelector<HTMLElement>(`[data-row="${CSS.escape(rowId(added))}"]`);
    if (!row) return;
    // Scroll the results box only (never the page), just enough to show it.
    const top = row.offsetTop - container.offsetTop;
    if (top < container.scrollTop) container.scrollTop = top;
    else if (top + row.offsetHeight > container.scrollTop + container.clientHeight) {
      container.scrollTop = top + row.offsetHeight - container.clientHeight;
    }
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const flash = getComputedStyle(row).getPropertyValue("--color-wash-strong").trim();
    if (flash) row.animate([{ backgroundColor: flash }, { backgroundColor: "transparent" }], NEW_ROW_FLASH_MS);
  }, [rows]);
  return box;
}

/** Where to collect from on Hacker News, each place the same way: a
 * checkbox to collect from it, and words to match (optional for the lists,
 * where blank collects every post; required for comments). "+ Another search"
 * adds a second set of words to the same place. */
function HnLists({ batch }: { batch: SourceBatch }) {
  return (
    <fieldset>
      <legend className="sr-only">Hacker News</legend>
      <div className="mb-1.5 grid grid-cols-[minmax(0,13rem)_minmax(0,1fr)] gap-x-3 text-xs text-muted">
        <span>Collect from</span>
        <span>Words to match</span>
      </div>
      <ul className="divide-y divide-hairline border-y border-hairline">
        {Object.values(HN_LISTS).map((list) => (
          <HnListRow key={list} list={list} batch={batch} />
        ))}
      </ul>
      {/* How words combine, said once: HN's search has no typed OR. */}
      <p className="mt-2 text-xs text-muted">
        Every word in a box must appear. <code className="font-mono whitespace-nowrap">&quot;home lab&quot;</code>{" "}
        matches the phrase; <code className="font-mono whitespace-nowrap">-kubernetes</code> leaves a word out.{" "}
        <a
          href={HN_SEARCH_SYNTAX_URL}
          target="_blank"
          rel="noreferrer"
          className="inline-flex items-center gap-0.5 font-medium text-accent hover:underline"
        >
          How HN search works
          <ArrowTopRightOnSquareIcon aria-hidden className="size-3" />
          <span className="sr-only">(opens in a new tab)</span>
        </a>
      </p>
    </fieldset>
  );
}

function HnListRow({ list, batch }: { list: HnList; batch: SourceBatch }) {
  const entries = batch.hn.filter((entry) => entry.list === list);
  const on = entries.length > 0;
  const comments = list === HN_LISTS.COMMENTS;
  const label = HN_LIST_LABEL[list];
  return (
    <li className="grid grid-cols-[minmax(0,13rem)_minmax(0,1fr)] gap-x-3 py-2.5 text-sm">
      <label className="flex cursor-pointer items-start gap-2">
        <Checkbox checked={on} onChange={() => batch.toggleHn(list)} className="relative top-0.5" />
        <span>
          <span className="block font-medium text-foreground">{label}</span>
          <span className="block text-xs text-muted">{HN_LIST_DESCRIPTION[list]}</span>
        </span>
      </label>
      {on ? (
        <div className="space-y-1.5">
          {entries.map((entry, at) => (
            <div key={entry.id} className="flex items-center gap-1">
              {at > 0 && <span className="w-5 shrink-0 text-xs text-muted">or</span>}
              <Input
                aria-label={`${label}: words to match`}
                value={entry.value}
                placeholder={comments ? "Required" : "Any post"}
                invalid={comments && !entry.value.trim()}
                onChange={(event) => batch.setHnQuery(entry.id, event.target.value)}
                className="py-1"
              />
              {at > 0 && (
                <button
                  type="button"
                  onClick={() => batch.remove(entry)}
                  className="shrink-0 rounded-sm p-1 text-faint hover:bg-wash hover:text-foreground"
                >
                  <span className="sr-only">Remove this search</span>
                  <XMarkIcon aria-hidden className="size-4" />
                </button>
              )}
            </div>
          ))}
          <button
            type="button"
            onClick={() => batch.addHnSearch(list)}
            className="text-xs font-medium text-accent hover:underline"
          >
            + Another search
          </button>
        </div>
      ) : (
        <span className="self-center text-xs text-faint">Not collected</span>
      )}
    </li>
  );
}

// Each status's icon, its color, and how its words read (a problem stands
// out; the rest stay quiet).
const STATUS_ICON = {
  warning: { Icon: ExclamationTriangleIcon, tone: "text-warning", text: "font-medium text-warning" },
  ready: { Icon: CheckCircleIcon, tone: "text-success", text: "text-foreground" },
  duplicate: { Icon: MinusCircleIcon, tone: "text-faint", text: "text-foreground" },
} as const;

/** One status as an icon and a count; the words are for hover and screen
 * readers. Without a count, the words show. */
function Status({ icon, count, label }: { icon: keyof typeof STATUS_ICON; count?: number; label: string }) {
  const { Icon, tone, text } = STATUS_ICON[icon];
  return (
    <span
      title={label}
      className={`inline-flex items-center gap-1 text-sm tabular-nums ${text}`}
    >
      <Icon aria-hidden className={`size-4 ${tone}`} />
      {count === undefined ? (
        label
      ) : (
        <>
          <span aria-hidden>{formatCount(count)}</span>
          <span className="sr-only">{label}</span>
        </>
      )}
    </span>
  );
}

function StatusCounts({ rows }: { rows: BatchRow[] }) {
  if (rows.length === 0) return null;
  const by = countByGroup(rows);
  const needs = by[GROUP.NEEDS_YOU];
  const repeats = by[GROUP.DUPLICATE];
  return (
    <span className="inline-flex items-center gap-3">
      {needs > 0 && (
        <Status icon="warning" count={needs} label={`${formatCount(needs)} ${needs === 1 ? "needs" : "need"} you`} />
      )}
      {by[GROUP.READY] > 0 && (
        <Status icon="ready" count={by[GROUP.READY]} label={`${formatCount(by[GROUP.READY])} ready`} />
      )}
      {repeats > 0 && (
        <Status
          icon="duplicate"
          count={repeats}
          label={`${formatCount(repeats)} ${repeats === 1 ? "duplicate" : "duplicates"}`}
        />
      )}
    </span>
  );
}

/** What a section's lines become: problems first with their fixes, then
 * repeats and what the feed already has, then the ready ones under their
 * count (hideable). Empty, what the box's example lines
 * would become, level with them. */
function Results({
  section,
  rows,
  batch,
  readyOpen,
  onReadyOpen,
}: {
  section: Section;
  rows: BatchRow[];
  batch: SourceBatch;
  readyOpen: boolean;
  onReadyOpen: (open: boolean) => void;
}) {
  if (rows.length === 0) {
    return (
      <ul aria-label="What the example lines become" className="pt-[5px] text-ink/40 dark:text-paper/40">
        {SECTIONS[section].examples.map(({ becomes }) => (
          <li key={becomes} className="truncate px-3 leading-6">
            {becomes}
          </li>
        ))}
      </ul>
    );
  }
  const needsYou = rows.filter((row) => groupOf(row) === GROUP.NEEDS_YOU);
  const skipped = rows.filter((row) => groupOf(row) === GROUP.DUPLICATE);
  const ready = rows.filter((row) => groupOf(row) === GROUP.READY);
  return (
    <div className="py-1">
      <ul>
        {needsYou.map((row) => (
          <NeedsYouRow key={row.id} row={row} section={section} batch={batch} />
        ))}
        {skipped.map((row) => (
          <ResultRow key={row.id} row={row} batch={batch} aside={skippedBecause(row)} muted />
        ))}
      </ul>
      {ready.length > 0 && (
        <>
          <button
            type="button"
            aria-expanded={readyOpen}
            onClick={() => onReadyOpen(!readyOpen)}
            className="flex min-h-8 w-full items-center gap-2 px-3 text-left hover:bg-wash"
          >
            <CheckCircleIcon aria-hidden className="size-4 text-success" />
            <span className="flex-1 text-foreground">{formatCount(ready.length)} ready</span>
            <span className="text-muted">{readyOpen ? "Hide" : "Show"}</span>
          </button>
          {readyOpen && (
            <ul>
              {ready.map((row) => (
                <ResultRow
                  key={row.id}
                  row={row}
                  batch={batch}
                  indent
                  aside={batch.editing && !row.kept ? "New" : undefined}
                />
              ))}
            </ul>
          )}
        </>
      )}
    </div>
  );
}

/** Why a row isn't added, in a few words. */
function skippedBecause(row: BatchRow): string {
  return row.repeatsLine ? `Duplicate of line ${row.repeatsLine}` : "Duplicate";
}

/** Remove, beside the source's name: always there, faint until hovered. */
function RemoveButton({ row, batch }: { row: BatchRow; batch: SourceBatch }) {
  return (
    <button
      type="button"
      onClick={() => batch.remove(row)}
      className="-mr-1 shrink-0 rounded-sm p-0.5 text-faint hover:bg-wash hover:text-foreground focus-visible:text-foreground"
    >
      <span className="sr-only">Remove {row.line}</span>
      <XMarkIcon aria-hidden className="size-4" />
    </button>
  );
}

function ResultRow({
  row,
  batch,
  aside,
  muted,
  indent,
}: {
  row: BatchRow;
  batch: SourceBatch;
  aside?: string;
  muted?: boolean;
  indent?: boolean;
}) {
  return (
    <li
      data-row={rowId(row)}
      className={`group/row flex min-h-8 items-center gap-3 pr-3 hover:bg-wash ${indent ? "pl-9" : "pl-3"}`}
    >
      <span className={`min-w-0 flex-1 truncate ${muted ? "text-muted" : "text-foreground"}`} title={row.line}>
        {nameOf(row)}
      </span>
      {aside && <span className="shrink-0 text-muted">{aside}</span>}
      <RemoveButton row={row} batch={batch} />
    </li>
  );
}

/** A line that can't be added as it stands, and why; a web address missing
 * its https:// gets the fix on the row. One the server refused says why. */
function NeedsYouRow({ row, section, batch }: { row: BatchRow; section: Section; batch: SourceBatch }) {
  const fixed = row.problem ? fixFor(section, row.line) : null;
  return (
    <li data-row={rowId(row)} className="group/row px-3 py-2 hover:bg-wash">
      <div className="flex items-center gap-3">
        <span className="min-w-0 flex-1 truncate font-medium text-foreground" title={row.line}>
          {row.line}
        </span>
        <RemoveButton row={row} batch={batch} />
      </div>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className="text-danger">{row.problem || row.verdict?.error || "Can't be added"}</span>
        {fixed && (
          <button
            type="button"
            onClick={() => batch.replace(row, fixed)}
            className="rounded-sm border border-hairline bg-canvas px-2 py-0.5 text-xs font-medium text-foreground hover:bg-wash"
          >
            Use {fixed}
          </button>
        )}
      </div>
    </li>
  );
}
