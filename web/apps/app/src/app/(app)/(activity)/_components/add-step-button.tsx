"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { webRoutes, type AddAsk } from "@magpie/api-utils";
import { SearchMenu, matchesWords, type ButtonVariant } from "@magpie/ui";

import { LinkButton } from "@/app/_components/link-button";

/** A watch the button can add the step to. */
export type AddableWatch = { id: string; name: string };

/** A button that adds a step to a watch (`add`: any step, or one role's):
 * to the one watch's page, ready to add it at the end of its chain, or, with
 * several, a menu of the watches to pick which. None without a watch to add
 * it to. The guide's "Add a step" and an empty list's "Add a filter" / "Add a
 * delivery". */
export function AddStepButton({
  label,
  add,
  addable,
  variant = "outline",
}: {
  label: string;
  add: AddAsk;
  addable: readonly AddableWatch[];
  variant?: ButtonVariant;
}) {
  const router = useRouter();
  const [query, setQuery] = useState("");
  const [only] = addable;
  if (!only) return null;
  if (addable.length === 1) {
    return (
      <LinkButton href={webRoutes.watchAdd(only.id, add)} variant={variant} size="sm">
        {label}
      </LinkButton>
    );
  }
  const shown = addable.filter((watch) => matchesWords(watch.name, query.trim()));
  return (
    <SearchMenu
      label={label}
      variant={variant}
      placeholder="Search watches"
      query={query}
      onQueryChange={setQuery}
      choices={shown.map((watch) => ({ key: watch.id, value: watch, content: watch.name }))}
      onPick={(watch) => router.push(webRoutes.watchAdd(watch.id, add))}
      noMatch="No watches match"
    />
  );
}
