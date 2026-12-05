"use client";

import { useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { RESULT, feedActions, fieldErrors, webRoutes } from "@magpie/api-utils";
import { Button, formatCount } from "@magpie/ui";

import { LinkButton } from "@/app/_components/link-button";
import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { PageFrame } from "../../_components/page-frame";
import { PageHeader } from "../../_components/page-header";
import { Section } from "../../_components/section";
import { countOf, sourcesToAdd, useSourceBatch } from "../_lib/use-source-batch";
import { AddSourcesPanel } from "./add-sources-panel";
import {
  EMPTY_FEED_FIELDS,
  FeedFields,
  checkFeedFields,
  feedFieldErrors,
  feedWriteOf,
  formLevelError,
  type FeedFieldValues,
} from "./feed-fields";

/** The new-feed page: the feed's settings over its starting sources (the
 * same add panel a feed's Sources tab uses). "Create feed" previews the
 * sources if the paste changed, stops on any that can't be added, then saves
 * the feed and its sources in one go and opens it. */
export function NewFeedForm() {
  const router = useRouter();
  const batch = useSourceBatch();
  const [values, setValues] = useState<FeedFieldValues>(EMPTY_FEED_FIELDS);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState("");
  const [saving, setSaving] = useState(false);

  async function create(event: FormEvent) {
    event.preventDefault();
    setFormError("");
    const problems = checkFeedFields(values);
    setErrors(problems);
    if (Object.keys(problems).length) return;
    setSaving(true);
    const rows = await batch.ready();
    if (rows === null) {
      setSaving(false);
      return;
    }
    if (countOf(rows).blocked > 0) {
      setSaving(false);
      setFormError("Some sources can't be added: fix or remove them first.");
      return;
    }
    const res = await feedActions.create({ ...feedWriteOf(values), is_active: true, sources: sourcesToAdd(rows) });
    setSaving(false);
    if (redirectIfUnauthenticated(res)) return;
    if (res.status !== RESULT.OK) {
      const fields = feedFieldErrors(fieldErrors(res.body));
      setErrors(fields);
      setFormError(formLevelError(fields, res.message));
      return;
    }
    router.push(webRoutes.feed(res.data.id ?? ""));
  }

  const adding = countOf(batch.rows).toAdd;
  return (
    <PageFrame>
      <PageHeader
        parent={{ label: "Feeds", href: webRoutes.feeds }}
        title="New feed"
        description="A feed polls the places you follow; watches then read what it collects."
      />
      <form onSubmit={(event) => void create(event)} noValidate className="max-w-3xl space-y-10">
        <FeedFields values={values} errors={errors} onChange={setValues} />
        <Section title="Sources">
          <div className="pt-4">
            <AddSourcesPanel batch={batch} />
          </div>
        </Section>
        <div className="flex flex-wrap items-center justify-end gap-3 border-t border-hairline pt-6">
          {formError && (
            <p role="alert" className="mr-auto text-sm text-danger">
              {formError}
            </p>
          )}
          <LinkButton href={webRoutes.feeds} variant="outline">
            Cancel
          </LinkButton>
          <Button type="submit" loading={saving}>
            {saving
              ? "Creating…"
              : adding > 0 && !batch.dirty
                ? `Create feed with ${formatCount(adding)} ${adding === 1 ? "source" : "sources"}`
                : "Create feed"}
          </Button>
        </div>
      </form>
    </PageFrame>
  );
}
