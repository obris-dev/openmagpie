"use client";

import { useState } from "react";
import { RESULT, feedActions } from "@magpie/api-utils";
import { Button, Dialog, formatCount, useNotification } from "@magpie/ui";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { countOf, sourcesToAdd, useSourceBatch } from "../_lib/use-source-batch";
import { AddSourcesPanel } from "./add-sources-panel";

/** Add a batch of sources to an existing feed: the add panel, checked against
 * what the feed already has (those are skipped), then one add. `onAdded`
 * gets the feed's new source total. */
export function AddSourcesDialog({
  feedId,
  open,
  onClose,
  onAdded,
}: {
  feedId: string;
  open: boolean;
  onClose: () => void;
  onAdded: (sourceCount: number) => void;
}) {
  const notify = useNotification();
  const batch = useSourceBatch(feedId);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  function close() {
    batch.reset();
    setError("");
    onClose();
  }

  async function add() {
    setError("");
    setSaving(true);
    const rows = await batch.ready();
    if (rows === null) {
      setSaving(false);
      return;
    }
    const sources = sourcesToAdd(rows);
    if (countOf(rows).blocked > 0 || sources.length === 0) {
      setSaving(false);
      setError(sources.length === 0 ? "Nothing new to add." : "Some sources can't be added: fix or remove them first.");
      return;
    }
    const res = await feedActions.addSources(feedId, sources);
    setSaving(false);
    if (redirectIfUnauthenticated(res)) return;
    if (res.status !== RESULT.OK) {
      setError(res.message);
      return;
    }
    notify({ title: `Added ${formatCount(res.data.added)} ${res.data.added === 1 ? "source" : "sources"}` });
    onAdded(res.data.source_count);
    close();
  }

  const adding = countOf(batch.rows).toAdd;
  return (
    <Dialog
      open={open}
      onClose={saving ? () => {} : close}
      title="Add sources"
      description="Paste a list or import an OPML file. Sources the feed already has are skipped."
      size="lg"
      footer={
        <>
          {error && (
            <p role="alert" className="mr-auto self-center text-sm text-danger">
              {error}
            </p>
          )}
          <Button variant="outline" onClick={close} disabled={saving}>
            Cancel
          </Button>
          <Button loading={saving} onClick={() => void add()}>
            {saving
              ? "Adding…"
              : adding > 0 && !batch.dirty
                ? `Add ${formatCount(adding)} ${adding === 1 ? "source" : "sources"}`
                : "Add sources"}
          </Button>
        </>
      }
    >
      <AddSourcesPanel batch={batch} />
    </Dialog>
  );
}
