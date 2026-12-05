"use client";

import { useState, type FormEvent } from "react";
import { RESULT, feedActions, fieldErrors } from "@magpie/api-utils";
import type { FeedView } from "@magpie/schema";
import { Button, Dialog, useNotification } from "@magpie/ui";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { FeedFields, checkFeedFields, feedFieldErrors, feedWriteOf, formLevelError, type FeedFieldValues } from "./feed-fields";
import { DEFAULT_RETENTION_DAYS } from "./feed-fields";

function valuesOf(feed: FeedView): FeedFieldValues {
  return {
    name: feed.name,
    pollIntervalSeconds: feed.poll_interval_seconds,
    retentionDays: String(feed.data?.retention_days ?? DEFAULT_RETENTION_DAYS),
  };
}

/** Edit a feed's settings (name, poll interval, retention). Its sources are
 * changed on the Sources tab, and Pause / Resume is its own button, so the
 * save sends the feed's current running state unchanged. */
export function EditFeedDialog({
  feed,
  open,
  onClose,
  onSaved,
}: {
  feed: FeedView;
  open: boolean;
  onClose: () => void;
  onSaved: (feed: FeedView) => void;
}) {
  const notify = useNotification();
  const [values, setValues] = useState(() => valuesOf(feed));
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState("");
  const [saving, setSaving] = useState(false);

  function close() {
    setValues(valuesOf(feed));
    setErrors({});
    setFormError("");
    onClose();
  }

  async function save(event: FormEvent) {
    event.preventDefault();
    const problems = checkFeedFields(values);
    setErrors(problems);
    setFormError("");
    if (Object.keys(problems).length) return;
    setSaving(true);
    const res = await feedActions.update(feed.id, { ...feedWriteOf(values), is_active: feed.is_active });
    setSaving(false);
    if (redirectIfUnauthenticated(res)) return;
    if (res.status !== RESULT.OK) {
      const fields = feedFieldErrors(fieldErrors(res.body));
      setErrors(fields);
      setFormError(formLevelError(fields, res.message));
      return;
    }
    const saved = res.data;
    onSaved({
      ...feed,
      name: saved.name,
      poll_interval_seconds: saved.poll_interval_seconds,
      data: saved.data,
      next_poll_at: saved.next_poll_at,
    });
    setErrors({});
    onClose();
    notify({ title: "Feed saved" });
  }

  return (
    <Dialog open={open} onClose={saving ? () => {} : close} title="Edit feed" size="md">
      <form id="edit-feed" onSubmit={(event) => void save(event)} noValidate className="space-y-4 pb-1">
        <FeedFields values={values} errors={errors} onChange={setValues} idPrefix="edit-feed" />
        {formError && (
          <p role="alert" className="text-sm text-danger">
            {formError}
          </p>
        )}
        <div className="flex justify-end gap-2 pt-2 pb-4">
          <Button type="button" variant="outline" onClick={close} disabled={saving}>
            Cancel
          </Button>
          <Button type="submit" loading={saving}>
            {saving ? "Saving…" : "Save"}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
