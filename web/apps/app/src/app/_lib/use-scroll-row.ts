"use client";

import { useCallback, useEffect, useRef, useState } from "react";

/** How far one step scrolls the row: most of what's showing, so the next
 * item lands in view with the last one still in sight. */
const STEP = 0.8;

/** A row of items that scrolls sideways when it doesn't fit (a tab bar on a
 * phone). It keeps the open item in view, past either edge, whenever `open`
 * changes; says whether more lies past each edge (`more`), following the
 * row's size and each item's (an item's text changing, the font arriving),
 * which `contents` names; and scrolls a step either way (`scrollBy`, for the
 * edge arrows). The open item is the one marked `aria-current="page"`. */
export function useScrollRow(open: string | undefined, contents: string) {
  const row = useRef<HTMLUListElement>(null);
  const [more, setMore] = useState({ before: false, after: false });

  const measure = useCallback(() => {
    const el = row.current;
    if (!el) return;
    setMore({ before: el.scrollLeft > 1, after: el.scrollLeft + el.clientWidth < el.scrollWidth - 1 });
  }, []);

  // The open item in view, without scrolling the page itself. Again whenever
  // it changes: items that differ only by query keep the row mounted.
  useEffect(() => {
    const el = row.current;
    const item = el?.querySelector<HTMLElement>("[aria-current=page]");
    if (!el || !item) return;
    const start = item.offsetLeft - el.offsetLeft;
    const hidden = start < el.scrollLeft || start + item.offsetWidth > el.scrollLeft + el.clientWidth;
    if (hidden) el.scrollLeft = start - el.clientWidth / 4;
    measure();
  }, [open, measure]);

  useEffect(() => {
    const el = row.current;
    if (!el) return;
    measure();
    const resized = new ResizeObserver(measure);
    resized.observe(el);
    el.querySelectorAll("li").forEach((item) => resized.observe(item));
    return () => resized.disconnect();
  }, [contents, measure]);

  const scrollBy = (direction: -1 | 1) => {
    const el = row.current;
    if (el) el.scrollBy({ left: direction * el.clientWidth * STEP, behavior: "smooth" });
  };

  return { row, more, measure, scrollBy };
}
