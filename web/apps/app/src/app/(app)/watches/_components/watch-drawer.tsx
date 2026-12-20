"use client";

import { useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { XMarkIcon } from "@heroicons/react/16/solid";
import { RESULT, fieldErrors, watchActions, webRoutes } from "@magpie/api-utils";
import { Button, Drawer, FormActions, FormField, Input, formatCount } from "@magpie/ui";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { REQUIRED } from "@/app/_lib/form-copy";
import { REMOVE_ICON_BUTTON } from "@/app/_lib/icon-button";
import { AddFeedMenu, type PickedFeed } from "./add-feed-menu";

const FORM_ID = "watch-form";
const NEEDS_A_FEED = "Add at least one feed.";

/** The form's fields, as its errors are keyed and its ids end. */
const FIELD = { NAME: "name", FEEDS: "feeds" } as const;
/** Where the server says what's wrong with the feeds (or one of them). */
const FEED_IDS = "feed_ids";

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
      setErrors({ [FIELD.NAME]: blank ? REQUIRED : "", [FIELD.FEEDS]: feeds.length ? "" : NEEDS_A_FEED });
      document.getElementById(`${FORM_ID}-${blank ? FIELD.NAME : FIELD.FEEDS}`)?.focus();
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
      const nameProblem = fields[FIELD.NAME];
      const feedsProblem = Object.entries(fields).find(([key]) => key.startsWith(FEED_IDS))?.[1];
      setErrors({ [FIELD.NAME]: nameProblem ?? "", [FIELD.FEEDS]: feedsProblem ?? "" });
      setFormError(nameProblem || feedsProblem ? "" : res.message);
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
          <FormField label="Name" htmlFor={`${FORM_ID}-${FIELD.NAME}`} error={errors[FIELD.NAME] || undefined}>
            <Input
              id={`${FORM_ID}-${FIELD.NAME}`}
              value={name}
              maxLength={255}
              invalid={Boolean(errors[FIELD.NAME])}
              onChange={(event) => {
                setName(event.target.value);
                setErrors((current) => ({ ...current, [FIELD.NAME]: "" }));
                setFormError("");
              }}
            />
          </FormField>
          <FormField label="Feeds" htmlFor={`${FORM_ID}-${FIELD.FEEDS}`} error={errors[FIELD.FEEDS] || undefined}>
            <AddFeedMenu
              id={`${FORM_ID}-${FIELD.FEEDS}`}
              picked={feeds}
              onPick={(feed) => {
                setFeeds((current) => [...current, feed]);
                setErrors((current) => ({ ...current, [FIELD.FEEDS]: "" }));
                setFormError("");
              }}
            />
            {feeds.length > 0 && (
              <ul className="divide-y divide-hairline rounded-sm border border-hairline">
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
                      onClick={() => {
                        setFeeds((current) => current.filter((f) => f.id !== feed.id));
                        setFormError("");
                      }}
                      className={REMOVE_ICON_BUTTON}
                    >
                      <XMarkIcon aria-hidden className="size-4" />
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </FormField>
        </fieldset>
      </form>
    </Drawer>
  );
}
