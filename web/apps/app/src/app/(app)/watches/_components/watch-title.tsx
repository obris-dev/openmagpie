"use client";

import { useState, type KeyboardEvent } from "react";
import { PencilIcon } from "@heroicons/react/16/solid";
import { watchActions } from "@magpie/api-utils";
import type { WatchView } from "@magpie/schema";
import { fieldClasses, useNotification } from "@magpie/ui";

import { ensureOk } from "@/app/_lib/ensure-ok";
import { TITLE_ICON_BUTTON } from "@/app/_lib/icon-button";

/** A watch's name as its page's title, renamed in place: clicking it, or the
 * pencil beside it, turns it into a field; Enter or leaving it saves, Escape
 * keeps the old name. Its steps and feeds are untouched. Two pieces for the
 * page header: `title` (inside the heading: the name, or the field while
 * editing) and `action` (the pencil, beside the heading, so the heading reads
 * as the name alone). */
export function useWatchTitle(watch: WatchView, onRenamed: (watch: WatchView) => void) {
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
    // The field stays focused through a failed save (it's read-only while
    // saving, not disabled), so the name can be fixed straight away.
    if (!ensureOk(res, notify, "Couldn't rename the watch")) return;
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
    return {
      title: (
        <input
          aria-label="Watch name"
          // The page's title, so focus lands here when it opens for editing.
          autoFocus
          value={name}
          maxLength={255}
          readOnly={saving}
          onChange={(event) => setName(event.target.value)}
          onKeyDown={onKey}
          onBlur={() => void save()}
          // The field look (its own focus ring, drawn inside), at the title's
          // size and as wide as the name (with room to type), never past the row.
          size={Math.max(name.length + 2, 12)}
          className={fieldClasses(
            false,
            "-mx-1.5 w-auto max-w-full min-w-0 px-1.5 py-0 text-2xl font-semibold tracking-tight sm:text-2xl sm:leading-8",
          )}
        />
      ),
      action: null,
    };
  }

  return {
    // The name itself starts an edit for a pointer; the pencil is the
    // keyboard's (and a screen reader's) way in, so the name isn't a second
    // stop. The heading wraps or truncates it (never cut short on a phone).
    title: (
      <span onClick={start} className="cursor-text">
        {watch.name}
      </span>
    ),
    action: (
      <button type="button" onClick={start} aria-label="Rename watch" className={TITLE_ICON_BUTTON}>
        <PencilIcon aria-hidden className="size-4" />
      </button>
    ),
  };
}
