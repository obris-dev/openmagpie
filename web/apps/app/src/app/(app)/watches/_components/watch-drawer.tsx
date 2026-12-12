"use client";

import { useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { XMarkIcon } from "@heroicons/react/16/solid";
import { RESULT, fieldErrors, watchActions, webRoutes } from "@magpie/api-utils";
import { Button, Drawer, FormActions, FormField, Input, formatCount } from "@magpie/ui";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { AddFeedMenu, type PickedFeed } from "./add-feed-menu";

const FORM_ID = "watch-form";
const NEEDS_A_FEED = "Add at least one feed.";

/** A new watch: its name and the feeds it reads (at least one; the server
 * takes none, as the CLI may, but a watch with no feeds runs nothing). It's
 * created paused, so its steps can be added on its page before it runs, and
 * opens there. Mount it only while it's wanted, and unmount on `afterLeave`. */
export function WatchDrawer({
  open,
  onClose,
  afterLeave,
}: {
  open: boolean;
  onClose: () => void;
  afterLeave: () => void;
}) {
  const router = useRouter();
  const [name, setName] = useState("");
  const [feeds, setFeeds] = useState<PickedFeed[]>([]);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState("");
  const [saving, setSaving] = useState(false);
  const blank = !name.trim();

  async function create(event: FormEvent) {
    event.preventDefault();
    // A watch reads its feeds; one with none would run nothing.
    if (blank || feeds.length === 0) {
      setErrors({ name: blank ? "Required" : "", feeds: feeds.length ? "" : NEEDS_A_FEED });
      if (blank) document.getElementById(`${FORM_ID}-name`)?.focus();
      else document.querySelector<HTMLElement>(`#${FORM_ID}-feeds button`)?.focus();
      return;
    }
    setSaving(true);
    const res = await watchActions.create({
      name: name.trim(),
      feed_ids: feeds.map((feed) => feed.id),
      is_active: false,
      actions: [],
    });
    setSaving(false);
    if (redirectIfUnauthenticated(res)) return;
    if (res.status !== RESULT.OK) {
      const fields = fieldErrors(res.body);
      const feedsProblem = Object.entries(fields).find(([key]) => key.startsWith("feed_ids"))?.[1];
      setErrors({ name: fields.name ?? "", feeds: feedsProblem ?? "" });
      setFormError(fields.name || feedsProblem ? "" : res.message);
      return;
    }
    onClose();
    router.push(webRoutes.watch(res.data.id ?? ""));
  }

  // The footer says only what no field can: a refusal of the whole watch.
  const note = formError ? (
    <p role="alert" className="text-danger">
      {formError}
    </p>
  ) : null;

  return (
    <Drawer
      open={open}
      onClose={saving ? () => {} : onClose}
      afterLeave={afterLeave}
      width="md"
      title="New watch"
      footer={
        <FormActions note={note}>
          <Button type="button" variant="outline" onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          <Button type="submit" form={FORM_ID} loading={saving}>
            {saving ? "Creating…" : "Create watch"}
          </Button>
        </FormActions>
      }
    >
      <form id={FORM_ID} onSubmit={(event) => void create(event)} noValidate>
        <fieldset disabled={saving} className="min-w-0 space-y-6">
          <FormField label="Name" htmlFor={`${FORM_ID}-name`} error={errors.name || undefined}>
            <Input
              id={`${FORM_ID}-name`}
              value={name}
              maxLength={255}
              invalid={Boolean(errors.name)}
              onChange={(event) => {
                setName(event.target.value);
                setErrors((current) => ({ ...current, name: "" }));
              }}
            />
          </FormField>
          <div id={`${FORM_ID}-feeds`} className="space-y-2">
            <p className="text-sm font-medium text-foreground">Feeds</p>
            <AddFeedMenu
              picked={feeds}
              onPick={(feed) => {
                setFeeds((current) => [...current, feed]);
                setErrors((current) => ({ ...current, feeds: "" }));
              }}
            />
            {errors.feeds && (
              <p role="alert" className="text-sm text-danger">
                {errors.feeds}
              </p>
            )}
            {feeds.length > 0 && (
              <ul className="divide-y divide-hairline rounded-md border border-hairline">
                {feeds.map((feed) => (
                  <li key={feed.id} className="flex items-center gap-3 py-2 pr-1.5 pl-3">
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-sm text-foreground">{feed.name}</span>
                      <span className="block text-xs text-muted">
                        {formatCount(feed.source_count ?? 0)} {feed.source_count === 1 ? "source" : "sources"}
                      </span>
                    </span>
                    <button
                      type="button"
                      aria-label={`Remove ${feed.name}`}
                      onClick={() => setFeeds((current) => current.filter((f) => f.id !== feed.id))}
                      className="inline-grid size-7 place-items-center rounded-md text-muted hover:bg-wash hover:text-foreground focus-visible:outline-2 focus-visible:outline-focus max-sm:size-11"
                    >
                      <XMarkIcon aria-hidden className="size-4" />
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </fieldset>
      </form>
    </Drawer>
  );
}
