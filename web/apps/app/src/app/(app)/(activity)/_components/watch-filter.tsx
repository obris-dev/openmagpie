"use client";

import { useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { CheckIcon, ChevronDownIcon, EyeIcon } from "@heroicons/react/16/solid";
import { webRoutes } from "@magpie/api-utils";
import type { ActivityWatch } from "@magpie/schema";
import { Highlight, SearchMenu, buttonClasses, cn } from "@magpie/ui";

import { HEADER_BUTTON_CLASS } from "../../_components/page-header";
import { watchChoices } from "../_lib/watch-filter";

/** The value that narrows to no watch. */
const ALL = "";

/** Which watch Activity is narrowed to: every watch, or one of those with
 * something in the range (and the one asked for). A header button like the
 * range picker's, opening a menu that searches the watches by name as the
 * Add a feed menu searches feeds (one menu's worth at a time; typing
 * narrows). Picking one keeps the tab and the range and closes an open run,
 * which may not be in it. */
export function WatchFilter({ watchId, watches }: { watchId: string | undefined; watches: readonly ActivityWatch[] }) {
  const router = useRouter();
  const params = useSearchParams();
  const [query, setQuery] = useState("");
  const current = watches.find((watch) => watch.id === watchId);
  const words = query.trim();
  const picked = watchId ?? ALL;

  function choice(value: string, name: string) {
    return {
      key: value || "all",
      value,
      content: (
        <span className="flex items-center justify-between gap-3">
          <span className="truncate">
            <Highlight text={name} query={words} />
          </span>
          {value === picked && <CheckIcon aria-hidden className="size-4 shrink-0 text-accent" />}
        </span>
      ),
    };
  }
  const choices = [
    ...(words ? [] : [choice(ALL, "All watches")]),
    ...watchChoices(watches, words).map((watch) => choice(watch.id, watch.name)),
  ];

  function pick(next: string) {
    router.push(
      webRoutes.activity({
        outcome: params.get("outcome") || undefined,
        since: params.get("since") || undefined,
        until: params.get("until") || undefined,
        watch: next || undefined,
      }),
      { scroll: false },
    );
  }

  return (
    <SearchMenu
      label="Watch"
      placeholder="Search watches"
      query={query}
      onQueryChange={setQuery}
      choices={choices}
      onPick={pick}
      noMatch={watches.length === 0 ? "No watches in this range" : "No watches match"}
      buttonClassName={buttonClasses({ variant: "outline", size: "sm" }, cn(HEADER_BUTTON_CLASS, "max-w-60 gap-2"))}
      buttonContent={
        <>
          <EyeIcon aria-hidden className="size-4 shrink-0 text-muted" />
          <span className="truncate">{current?.name ?? "All watches"}</span>
          <ChevronDownIcon aria-hidden className="size-4 shrink-0 text-muted" />
        </>
      }
    />
  );
}
