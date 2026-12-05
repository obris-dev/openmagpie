"use client";

import { useId } from "react";
import { XMarkIcon } from "@heroicons/react/20/solid";
import {
  Button,
  FormField,
  Input,
  STATUS_TONE,
  Select,
  StatusDot,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  Textarea,
  formatCount,
  type StatusTone,
} from "@magpie/ui";

import { sourceKindLabel } from "../_lib/format";
import { ADD_AS, type AddAs } from "../_lib/parse-sources";
import { VERDICT, type BatchCounts, type BatchRow, type SourceBatch } from "../_lib/use-source-batch";

// The ways a paste can be read, as the picker names them.
const ADD_AS_LABEL: Record<AddAs, string> = {
  [ADD_AS.AUTO]: "Work it out from each line",
  [ADD_AS.SUBREDDIT]: "Subreddits",
  [ADD_AS.RSS]: "RSS or Atom feeds",
  [ADD_AS.YOUTUBE]: "YouTube searches",
  [ADD_AS.HN_COMMENTS]: "Hacker News comment searches",
  [ADD_AS.PRODUCT_HUNT]: "Product Hunt topics",
};
const KINDS = Object.values(ADD_AS).filter((as) => as !== ADD_AS.AUTO);

/** How a row's verdict reads in the preview. */
function rowStatus(row: BatchRow): { label: string; tone: StatusTone; note?: string } {
  if (row.problem) return { label: "Not recognized", tone: STATUS_TONE.WARNING, note: row.problem };
  switch (row.verdict?.status) {
    case VERDICT.NEW:
      return { label: "New", tone: STATUS_TONE.POSITIVE };
    case VERDICT.EXISTS:
      return { label: "Already on this feed", tone: STATUS_TONE.NEUTRAL };
    case VERDICT.DUPLICATE:
      return { label: "Repeated", tone: STATUS_TONE.NEUTRAL, note: row.verdict.error };
    case VERDICT.INVALID:
      return { label: "Can't add", tone: STATUS_TONE.DANGER, note: row.verdict.error };
    default:
      return { label: "Not checked", tone: STATUS_TONE.NEUTRAL };
  }
}

/** "28 to add | 2 already on this feed | 1 to fix", the preview's tally. */
export function batchSummary(counts: BatchCounts): string {
  const parts = [`${formatCount(counts.toAdd)} to add`];
  if (counts.exists) parts.push(`${formatCount(counts.exists)} already on this feed`);
  if (counts.duplicate) parts.push(`${formatCount(counts.duplicate)} repeated`);
  if (counts.blocked) parts.push(`${formatCount(counts.blocked)} to fix or remove`);
  return parts.join(" | ");
}

/** Sources to add, a batch at a time: paste a list (each line read as the
 * picker says), import an OPML file, tag them all, then preview what the
 * server would do with each before anything is saved. The parent owns the
 * batch (`useSourceBatch`) and the action that adds it. */
export function AddSourcesPanel({ batch }: { batch: SourceBatch }) {
  const id = useId();
  const { rows, counts } = batch;

  return (
    <div className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-2">
        <FormField label="Add as" htmlFor={`${id}-as`}>
          <Select id={`${id}-as`} value={batch.addAs} onChange={(event) => batch.setAddAs(event.target.value as AddAs)}>
            {Object.values(ADD_AS).map((as) => (
              <option key={as} value={as}>
                {ADD_AS_LABEL[as]}
              </option>
            ))}
          </Select>
        </FormField>
        <FormField label="Or import an OPML file" htmlFor={`${id}-opml`} hint="The file feed readers export.">
          <input
            id={`${id}-opml`}
            type="file"
            accept=".opml,.xml,text/xml,application/xml"
            onChange={(event) => void batch.opmlFile(event.target.files?.[0] ?? null)}
            className="block w-full text-sm text-muted file:mr-3 file:h-9 file:cursor-pointer file:rounded-sm file:border file:border-edge file:bg-canvas file:px-3 file:text-sm file:font-medium file:text-foreground hover:file:bg-wash"
          />
        </FormField>
      </div>
      <FormField
        label="Sources, one per line"
        htmlFor={`${id}-text`}
        hint="r/selfhosted, a subreddit or RSS address, a Product Hunt topic link, a YouTube search link. Lines starting with # are skipped."
      >
        <Textarea
          id={`${id}-text`}
          rows={6}
          value={batch.text}
          onChange={(event) => batch.setText(event.target.value)}
          placeholder={"r/selfhosted\nhttps://example.com/feed.xml\nhttps://www.producthunt.com/topics/developer-tools"}
          spellCheck={false}
          className="font-mono"
        />
      </FormField>
      <FormField
        label="Tags for all of them (optional)"
        htmlFor={`${id}-tags`}
        hint="key=value, comma-separated: team=growth, region=eu"
        error={batch.tagsProblem}
      >
        <Input
          id={`${id}-tags`}
          value={batch.tags}
          invalid={Boolean(batch.tagsProblem)}
          onChange={(event) => batch.setTags(event.target.value)}
        />
      </FormField>
      <div className="flex flex-wrap items-center gap-3">
        <Button
          type="button"
          variant="outline"
          loading={batch.checking}
          disabled={Boolean(batch.tagsProblem)}
          onClick={() => void batch.preview()}
        >
          {batch.checking ? "Checking…" : "Preview"}
        </Button>
        <p className="text-sm text-muted" aria-live="polite">
          {batch.failed
            ? <span className="text-danger">{batch.failed}</span>
            : rows.length > 0 && !batch.dirty
              ? batchSummary(counts)
              : batch.dirty
                ? "Preview to see what each line adds."
                : null}
        </p>
      </div>
      {rows.length > 0 && (
        <Table>
          <TableHead>
            <TableRow>
              <TableHeader>Source</TableHeader>
              <TableHeader className="hidden md:table-cell">Kind</TableHeader>
              <TableHeader>Status</TableHeader>
              <TableHeader>
                <span className="sr-only">Remove</span>
              </TableHeader>
            </TableRow>
          </TableHead>
          <TableBody>
            {rows.map((row) => {
              const status = rowStatus(row);
              return (
                <TableRow key={row.key}>
                  <TableCell className="w-full max-w-0">
                    <p className="truncate font-medium text-foreground">{row.verdict?.display || row.line}</p>
                    {status.note && <p className="mt-0.5 text-xs text-muted">{status.note}</p>}
                    {row.problem && (
                      <Select
                        aria-label={`Add "${row.line}" as`}
                        className="mt-2 max-w-60"
                        value=""
                        onChange={(event) => batch.readAs(row.key, event.target.value as AddAs)}
                      >
                        <option value="" disabled>
                          Add it as…
                        </option>
                        {KINDS.map((as) => (
                          <option key={as} value={as}>
                            {sourceKindLabel(as)}
                          </option>
                        ))}
                      </Select>
                    )}
                  </TableCell>
                  <TableCell className="hidden whitespace-nowrap md:table-cell">
                    {row.source ? sourceKindLabel(row.source.spec.kind) : ""}
                  </TableCell>
                  <TableCell className="whitespace-nowrap">
                    <StatusDot label={status.label} tone={status.tone} />
                  </TableCell>
                  <TableCell>
                    <button
                      type="button"
                      onClick={() => batch.remove(row.key)}
                      className="rounded-sm p-1 text-muted hover:bg-wash hover:text-foreground"
                    >
                      <span className="sr-only">Remove {row.line}</span>
                      <XMarkIcon aria-hidden className="h-4 w-4" />
                    </button>
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      )}
    </div>
  );
}
