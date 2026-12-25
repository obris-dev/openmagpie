"use client";

import { useEffect, useEffectEvent, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { RESULT, feedActions, fieldErrors, isGone, webRoutes } from "@magpie/api-utils";
import type { FeedListItem } from "@magpie/schema";
import { AdvancedSettings, Button, Drawer, FormActions, Skeleton, formatCount, useNotification } from "@magpie/ui";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { withoutEdited } from "@/app/_lib/form-check";
import { SLOW_READ_MS } from "@/app/_lib/slow-read";
import { ReadFailed } from "../../_components/read-failed";
import { pollIntervalOf } from "../_lib/poll-interval";
import { GROUP, canSave, groupOf, useSourceBatch } from "../_lib/use-source-batch";
import { pendingNote } from "../_lib/source-batch";
import { FIRST_POLL_NOW, firstPollMaxHours, firstPollOf, type FirstPollChoice } from "../_lib/first-poll";
import { AddSourcesPanel } from "./add-sources-panel";
import { FirstPollField } from "./first-poll-field";
import { FeedFields } from "./feed-fields";
import {
  DEFAULT_RETENTION_DAYS,
  EMPTY_FEED_FIELDS,
  checkFeedFields,
  editedFeedFields,
  feedFieldErrors,
  feedWriteOf,
  formLevelError,
  type FeedFieldValues,
} from "../_lib/feed-form";
import { deletedTitle } from "@/app/_lib/form-copy";

const FORM_ID = "feed-form";
// A feed polls its sources; one without any collects nothing.
const NEEDS_A_SOURCE = "Add at least one source.";

function valuesOf(feed: FeedListItem): FeedFieldValues {
  return {
    name: feed.name,
    poll: pollIntervalOf(feed.poll_interval_seconds),
    retentionDays: String(feed.data?.retention_days ?? DEFAULT_RETENTION_DAYS),
  };
}

/** What saving an edit will do to the sources: "3 to add | 2 to remove". */
function changesOf(added: number, dropped: number): string {
  const parts = [];
  if (added) parts.push(`${formatCount(added)} to add`);
  if (dropped) parts.push(`${formatCount(dropped)} to remove`);
  return parts.join(" | ");
}

/** A feed, all on one surface: its settings over its sources (a section per
 * kind). Without `feed` it creates one, then opens it; with `feed` it edits
 * one, starting from every source it has, and saving replaces its settings
 * and its set of sources (kept ones carry on where they are, removed
 * ones lose theirs). A feed deleted elsewhere closes it, saying so. Mount it
 * only while it's wanted, and unmount on `afterLeave`, so each opening
 * starts fresh. */
export function FeedDrawer<F extends FeedListItem>({
  open,
  onClose,
  afterLeave,
  feed,
  onSaved,
  onGone,
}: {
  open: boolean;
  onClose: () => void;
  afterLeave: () => void;
  /** The feed to edit (a list row or the full feed); none creates one. */
  feed?: F;
  onSaved?: (feed: F) => void;
  /** Where the page goes once the feed is found deleted elsewhere (the
   * drawer has closed and said so). */
  onGone: () => void;
}) {
  const router = useRouter();
  const notify = useNotification();
  const batch = useSourceBatch();
  const [values, setValues] = useState<FeedFieldValues>(() => (feed ? valuesOf(feed) : EMPTY_FEED_FIELDS));
  // Where new sources' first poll starts (an edit's added ones only). A
  // paused feed takes none: resuming starts every source from now.
  const [firstPoll, setFirstPoll] = useState<FirstPollChoice>(FIRST_POLL_NOW);
  const paused = feed ? !feed.is_active : false;
  const maxHours = firstPollMaxHours({
    polled: Boolean(feed?.last_polled_at),
    retentionDays: Number(values.retentionDays) || DEFAULT_RETENTION_DAYS,
  });
  const firstPollNow = firstPollOf(firstPoll, { paused, maxHours });
  const firstPollIssue = firstPollNow.problem;
  const firstPollChanged = firstPollNow.summary;
  // Counts the Saves the first poll stopped. Its problem shows from the first
  // one on, as the form's other checks do; each one opens Advanced again (a
  // new number) and, when nothing above it needs fixing, moves the focus to
  // the amount (once Advanced has drawn open: before then it's hidden).
  const [firstPollTries, setFirstPollTries] = useState(0);
  const [focusFirstPoll, setFocusFirstPoll] = useState(false);
  const firstPollShown = firstPollTries ? firstPollIssue : "";
  useEffect(() => {
    if (focusFirstPoll) document.getElementById(`${FORM_ID}-first-poll-ago`)?.focus();
  }, [focusFirstPoll, firstPollTries]);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState("");
  const [saving, setSaving] = useState(false);
  const [loaded, setLoaded] = useState(!feed);
  const [loadFailed, setLoadFailed] = useState(false);
  // Bumped by Retry: the sources read again.
  const [attempt, setAttempt] = useState(0);
  // The sources' read has taken long enough to show a skeleton.
  const [slow, setSlow] = useState(false);
  const { load } = batch;
  const feedId = feed?.id;

  /** The feed was deleted elsewhere: nothing here can save, so the drawer
   * closes, says so, and the page moves on (`onGone`). */
  function gone() {
    onClose();
    notify({ title: deletedTitle(feed?.name ?? "The feed") });
    onGone();
  }
  const goneEvent = useEffectEvent(gone);

  // Editing starts from every source the feed has.
  useEffect(() => {
    if (!feedId) return;
    let cancelled = false;
    async function read(id: string) {
      const res = await feedActions.allSources(id);
      if (cancelled || redirectIfUnauthenticated(res)) return;
      if (isGone(res)) return goneEvent();
      if (res.status !== RESULT.OK) {
        setLoadFailed(true);
        return;
      }
      load(res.data.items ?? []);
      setLoaded(true);
    }
    void read(feedId);
    return () => {
      cancelled = true;
    };
  }, [feedId, load, attempt]);

  // Nothing for a quick read, then a skeleton (DESIGN.md, Loading).
  useEffect(() => {
    if (loaded || loadFailed) return;
    const timer = setTimeout(() => setSlow(true), SLOW_READ_MS);
    return () => {
      clearTimeout(timer);
      setSlow(false);
    };
  }, [loaded, loadFailed, attempt]);

  function changed(next: FeedFieldValues) {
    // What the last save said was about the values sent then.
    setErrors((current) => withoutEdited(current, editedFeedFields(values, next)));
    setFormError("");
    setValues(next);
  }

  async function save(event: FormEvent) {
    event.preventDefault();
    setFormError("");
    const problems = checkFeedFields(values);
    setErrors(problems);
    // An edit that adds no source has no first poll to start.
    const firstPollStops = Boolean(firstPollIssue) && (!feed || batch.rows.some((row) => !row.kept));
    if (firstPollStops) {
      setFocusFirstPoll(!Object.keys(problems).length);
      setFirstPollTries((count) => count + 1);
    }
    if (Object.keys(problems).length || firstPollStops) return;
    setSaving(true);
    const rows = await batch.ready();
    if (rows === null || !canSave(rows)) {
      setSaving(false);
      if (rows) setFormError("Some sources can't be added: fix or remove them first.");
      return;
    }
    const sources = batch.sourcesOf(rows, firstPollNow.start());
    if (sources.length === 0) {
      setSaving(false);
      setFormError(NEEDS_A_SOURCE);
      return;
    }
    if (feed) await saveEdit(feed, sources);
    else await create(sources);
    setSaving(false);
  }

  async function create(sources: ReturnType<typeof batch.sourcesOf>) {
    const res = await feedActions.create({ ...feedWriteOf(values), is_active: true, sources });
    if (redirectIfUnauthenticated(res)) return;
    if (res.status !== RESULT.OK) {
      const fields = feedFieldErrors(fieldErrors(res.body));
      setErrors(fields);
      setFormError(formLevelError(fields, res.message));
      return;
    }
    onClose();
    router.push(webRoutes.feed(res.data.id ?? ""));
  }

  async function saveEdit(current: F, sources: ReturnType<typeof batch.sourcesOf>) {
    // One request: the settings and the whole set of sources, saved together
    // or not at all. A PUT replaces the feed's config, so carry over what this
    // form doesn't edit (a default field map set from the CLI).
    const write = feedWriteOf(values);
    const res = await feedActions.update(current.id, {
      ...write,
      data: { ...current.data, ...write.data },
      is_active: current.is_active,
      sources,
    });
    if (redirectIfUnauthenticated(res)) return;
    if (isGone(res)) return gone();
    if (res.status !== RESULT.OK) {
      const fields = fieldErrors(res.body);
      const sourcesProblem = Object.entries(fields).find(([key]) => key.startsWith("sources"))?.[1];
      const feedFields = feedFieldErrors(fields);
      setErrors(feedFields);
      setFormError(sourcesProblem ?? formLevelError(feedFields, res.message));
      return;
    }
    const saved = res.data;
    onSaved?.({
      ...current,
      name: saved.name,
      poll_interval_seconds: saved.poll_interval_seconds,
      data: saved.data,
      next_poll_at: saved.next_poll_at,
      source_count: saved.source_count,
    });
    // The feed page showing the new settings is the confirmation.
    onClose();
  }

  const changes = batch.editing ? changesOf(batch.added, batch.dropped) : "";
  const hasSources =
    batch.others.length > 0 || batch.rows.some((row) => row.source && groupOf(row) === GROUP.READY);
  const note = formError ? (
    <p role="alert" className="text-danger">
      {formError}
    </p>
  ) : batch.pending > 0 ? (
    <p className="text-muted">{pendingNote(batch.pending)}</p>
  ) : loaded && !hasSources ? (
    <p className="text-muted">{NEEDS_A_SOURCE}</p>
  ) : changes ? (
    <p className="text-muted">{changes}</p>
  ) : null;

  return (
    <Drawer
      open={open}
      onClose={saving ? () => {} : onClose}
      afterLeave={afterLeave}
      width="4xl"
      title={feed ? `Edit ${feed.name}` : "New feed"}
      description={feed ? undefined : "A feed polls the places you follow; watches then read what it collects."}
      footer={
        <FormActions note={note}>
          <Button type="button" variant="outline" onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          <Button type="submit" form={FORM_ID} loading={saving} disabled={!loaded || batch.pending > 0 || !hasSources}>
            {feed ? (saving ? "Saving…" : "Save changes") : saving ? "Creating…" : "Create feed"}
          </Button>
        </FormActions>
      }
    >
      <form id={FORM_ID} onSubmit={(event) => void save(event)} noValidate>
        {/* Off while saving: what's sent was read when Save was pressed, so
            anything typed after it would be dropped when the drawer closes. */}
        <fieldset disabled={saving} className="min-w-0 space-y-8">
          <div className="max-w-3xl">
            <FeedFields values={values} errors={errors} onChange={changed} idPrefix={FORM_ID} />
          </div>
          <section aria-labelledby={`${FORM_ID}-sources`}>
            <h3 id={`${FORM_ID}-sources`} className="border-b border-hairline pb-2 text-base font-semibold text-foreground">
              Sources
            </h3>
            <div className="pt-4">
              {loadFailed ? (
                <ReadFailed
                  words="Couldn't load this feed's sources."
                  onRetry={() => {
                    setLoadFailed(false);
                    setAttempt((count) => count + 1);
                  }}
                />
              ) : loaded ? (
                <AddSourcesPanel batch={batch} />
              ) : (
                <div className="space-y-2" role="status">
                  <span className="sr-only">Loading this feed&apos;s sources…</span>
                  {slow && (
                    <>
                      <Skeleton className="h-9 w-full" />
                      <Skeleton className="h-24 w-full" />
                    </>
                  )}
                </div>
              )}
            </div>
          </section>
          <AdvancedSettings changed={firstPollChanged ? [firstPollChanged] : []} open={firstPollShown ? firstPollTries : 0}>
            <FirstPollField
              label={feed ? "First poll of new sources starts from" : "First poll starts from"}
              choice={firstPoll}
              onChange={(next) => {
                setFirstPoll(next);
                setFormError("");
              }}
              problem={firstPollShown}
              paused={paused}
              idPrefix={`${FORM_ID}-first-poll`}
            />
          </AdvancedSettings>
        </fieldset>
      </form>
    </Drawer>
  );
}
