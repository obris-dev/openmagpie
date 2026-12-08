import type { Metadata } from "next";
import { cookies } from "next/headers";
import { notFound } from "next/navigation";
import { RESULT } from "@magpie/api-utils";
import { fetchStepRunsWithCookie, fetchWatchWithCookie } from "@magpie/api-utils/server";

import { StepPage } from "../../../_components/step-page";

export const metadata: Metadata = { title: "Step | OpenMagpie" };

/** One step of a watch: its settings and every run it has made. Outside the
 * watch's tabbed frame (it has its own header), so it reads the watch itself:
 * the step comes from the watch's chain, which gives its number, its config
 * and its neighbours. A step not on this watch is a 404; a failed runs read
 * leaves the list with a retry. */
export default async function WatchStepPage({ params }: { params: Promise<{ id: string; stepId: string }> }) {
  const { id, stepId } = await params;
  const cookie = (await cookies()).toString();
  const [watch, runs] = await Promise.all([fetchWatchWithCookie(cookie, id), fetchStepRunsWithCookie(cookie, stepId)]);
  if (watch.status === RESULT.MISSING) notFound();
  if (watch.status !== RESULT.OK) throw new Error("This watch could not be loaded.");
  const index = (watch.data.actions ?? []).findIndex((step) => step.id === stepId);
  if (index < 0) notFound();
  return <StepPage watch={watch.data} index={index} initialRuns={runs.status === RESULT.OK ? runs.data : null} />;
}
