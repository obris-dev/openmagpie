"use client";

import { useState, type KeyboardEvent } from "react";
import { PencilIcon } from "@heroicons/react/16/solid";
import { RESULT, fieldErrors, watchActions } from "@magpie/api-utils";
import type { WatchView } from "@magpie/schema";
import { useNotification } from "@magpie/ui";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";

/** A watch's name as its page's title, renamed in place: clicking it, or the
 * pencil beside it, turns it into a field; Enter or leaving it saves, Escape
 * keeps the old name. Its steps and feeds are untouched. */
export function WatchTitle({ watch, onRenamed }: { watch: WatchView; onRenamed: (watch: WatchView) => void }) {
  const notify = useNotification();
  const [editing, setEditing] = useState(false);
  const [name, setName] = useState(watch.name);
  const [saving, setSaving] = useState(false);

  function start() {
    setName(watch.name);
    setEditing(true);
  }

  async function save() {
    const next = name.trim();
    if (saving) return;
    if (!next || next === watch.name) {
      setEditing(false);
      return;
    }
    setSaving(true);
    const res = await watchActions.patch(watch.id, { name: next });
    setSaving(false);
    if (redirectIfUnauthenticated(res)) return;
    if (res.status !== RESULT.OK) {
      notify({ title: "Couldn't rename the watch", body: fieldErrors(res.body).name ?? res.message, isError: true });
      return;
    }
    // The new name in the title is the confirmation.
    onRenamed(res.data);
    setEditing(false);
  }

  function onKey(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "Enter") {
      event.preventDefault();
      void save();
    } else if (event.key === "Escape") {
      event.preventDefault();
      setEditing(false);
    }
  }

  if (editing) {
    return (
      <input
        aria-label="Watch name"
        // The page's title, so focus lands here when it opens for editing.
        autoFocus
        value={name}
        maxLength={255}
        disabled={saving}
        onChange={(event) => setName(event.target.value)}
        onKeyDown={onKey}
        onBlur={() => void save()}
        className="-mx-1.5 w-full min-w-0 rounded-sm border border-hairline bg-surface px-1.5 text-2xl font-semibold tracking-tight text-foreground outline-none focus-visible:border-focus"
      />
    );
  }

  return (
    <span className="group/title inline-flex max-w-full items-center gap-2">
      {/* The name itself starts an edit for a pointer; the pencil is the
          keyboard's (and a screen reader's) way in, so the name isn't a
          second stop. */}
      <span onClick={start} className="min-w-0 cursor-text truncate">
        {watch.name}
      </span>
      <button
        type="button"
        onClick={start}
        aria-label="Rename watch"
        className="inline-grid size-7 shrink-0 place-items-center rounded-md text-muted hover:bg-wash hover:text-foreground focus-visible:outline-2 focus-visible:outline-focus max-sm:size-11"
      >
        <PencilIcon aria-hidden className="size-4" />
      </button>
    </span>
  );
}
