import type { Metadata } from "next";
import { cookies } from "next/headers";
import { notFound } from "next/navigation";
import { RESULT } from "@magpie/api-utils";
import { fetchStepRunsWithCookie, fetchWatchSummaryWithCookie, fetchWatchWithCookie } from "@magpie/api-utils/server";

import { StepPage } from "../../../_components/step-page";
import { RANGE_PRESET, rangeOf, searchReader } from "../../../_lib/range";
import { isOutcomeKey, outcomeFilter, stepOutcome } from "../../../_lib/steps";


export const metadata: Metadata = { title: "Step | OpenMagpie" };

/** One step of a watch: its settings and its runs, on a tab per outcome
 * (`?outcome=gated`; none is Processed). Outside the watch's tabbed frame (it has
 * its own header), so it reads the watch itself: the step comes from the
 * watch's chain, which gives its number, its config and its neighbours. The
 * tab counts come from the watch summary (the watch page's own counts) over
 * the range the URL asks for (`since` / `until`, the range picker's), and the
 * list reads the summary's resolved range, so a tab lists exactly what its
 * count counts. A step not on this watch, or an outcome its kind doesn't
 * have, is a 404; a failed runs read leaves the list with a retry, a failed
 * summary read the tabs without counts. */
export default async function WatchStepPage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string; stepId: string }>;
  searchParams: Promise<{ outcome?: string | string[]; since?: string | string[]; until?: string | string[] }>;
}) {
  const { id, stepId } = await params;
  const { outcome: rawOutcome, since, until } = await searchParams;
  // The range picker's (`since` / `until`; none is the last 7 days).
  const asked = rangeOf(searchReader({ since, until }));
  const cookie = (await cookies()).toString();
  const [watch, summary] = await Promise.all([
    fetchWatchWithCookie(cookie, id),
    fetchWatchSummaryWithCookie(cookie, id, asked),
  ]);
  if (watch.status === RESULT.MISSING) notFound();
  if (watch.status !== RESULT.OK) throw new Error("This watch could not be loaded.");
  const index = (watch.data.actions ?? []).findIndex((step) => step.id === stepId);
  const step = watch.data.actions?.[index];
  if (!step) notFound();

  // The tab: none (or an empty `?outcome=`) is All; a key this kind has no
  // outcome for is a 404.
  if (Array.isArray(rawOutcome)) notFound();
  const key = rawOutcome || null;
  if (key !== null && !isOutcomeKey(key)) notFound();
  const outcome = key === null ? null : stepOutcome(step, key);
  if (key !== null && outcome === null) notFound();

  const counts = summary.status === RESULT.OK ? (summary.data.steps?.find((s) => s.id === stepId) ?? null) : null;
  // The summary's whole range, resolved by the server (an ended one, like
  // yesterday, has an `until`). Unread, the range as asked, else the default.
  const range =
    summary.status === RESULT.OK
      ? { since: summary.data.since, until: summary.data.until }
      : { since: asked.since ?? RANGE_PRESET.LAST_7_DAYS, until: asked.until };
  const filter = outcomeFilter(outcome, range);
  // After the watch and summary: the filter needs the step's kind and the range.
  const runs = await fetchStepRunsWithCookie(cookie, stepId, filter);
  return (
    <StepPage
      watch={watch.data}
      index={index}
      initialKey={outcome?.key ?? null}
      counts={counts}
      asked={asked}
      range={range}
      initialRuns={runs.status === RESULT.OK ? runs.data : null}
    />
  );
}
