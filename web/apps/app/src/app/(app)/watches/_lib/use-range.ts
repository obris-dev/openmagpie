"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";

import { useHydrated } from "@/app/_lib/use-hydrated";
import { datesOf, describeRange, rangeOf, withRange, type RangeQuery, type RangeText } from "./range";

/** The range the page's URL asks for, how it reads, and a way to change it.
 * A calendar range reads in the reader's own time zone, which the server
 * doesn't know, so until hydrated only a range that reads the same anywhere
 * (a relative one) is described; an exact one waits a moment. `apply` keeps
 * the rest of the query (the open tab) and drops `clears` (a page's own
 * params a new range makes stale, like an open run). */
export function useRange(clears: readonly string[] = []): {
  query: RangeQuery;
  text: RangeText;
  apply: (next: RangeQuery) => void;
} {
  const params = useSearchParams();
  const pathname = usePathname();
  const router = useRouter();
  const hydrated = useHydrated();
  const query = rangeOf(params);
  const text = hydrated || datesOf(query) === null ? describeRange(query) : { label: "", phrase: "", exact: null };
  function apply(next: RangeQuery) {
    router.push(`${pathname}${withRange(params.toString(), next, clears)}`, { scroll: false });
  }
  return { query, text, apply };
}
