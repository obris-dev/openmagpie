"use client";

import { useEffect, useRef, useState } from "react";
import { Button, Dialog, cn } from "@magpie/ui";

import { MORE, type More } from "./clamped-text-more";


/** Text that can run long (a log step's line, a response, a filter's
 * prompt), cut at `lines` lines (DESIGN.md, "Many of a thing in a small
 * space": never a scroll box). In place, "Show more" opens the rest there and
 * "Show less" folds it back; in a dialog, "Show more" opens the whole text in
 * one, titled `label`. The link shows only when the text is cut: it measures,
 * and again when its width changes. `label` names what the text is (a field's
 * name, a setting's label) for a screen reader: the button reads "Show more of
 * body", so several in one place aren't the same button (DESIGN.md). */
export function ClampedText({
  text,
  label,
  className,
  more = MORE.IN_PLACE,
}: {
  text: string;
  label: string;
  className?: string;
  more?: More;
}) {
  const box = useRef<HTMLParagraphElement>(null);
  const [open, setOpen] = useState(false);
  const [cut, setCut] = useState(false);
  const inPlace = more === MORE.IN_PLACE;
  const unfolded = inPlace && open;

  useEffect(() => {
    const el = box.current;
    if (!el || unfolded) return;
    const measure = () => setCut(el.scrollHeight > el.clientHeight + 1);
    const resized = new ResizeObserver(measure);
    resized.observe(el);
    return () => resized.disconnect();
  }, [unfolded, text]);

  return (
    <div>
      <p ref={box} className={cn("[overflow-wrap:anywhere]", !unfolded && "line-clamp-4", className)}>
        {text}
      </p>
      {(cut || unfolded) && (
        <button
          type="button"
          aria-expanded={inPlace ? open : undefined}
          aria-haspopup={inPlace ? undefined : "dialog"}
          onClick={() => setOpen(!open)}
          className="mt-1 text-sm text-accent hover:underline"
        >
          {unfolded ? "Show less" : "Show more"}
          <span className="sr-only"> of {label}</span>
        </button>
      )}
      {!inPlace && (
        <Dialog
          open={open}
          onClose={() => setOpen(false)}
          title={label}
          size="md"
          footer={
            <Button variant="outline" onClick={() => setOpen(false)}>
              Close
            </Button>
          }
        >
          <p className="text-sm whitespace-pre-wrap text-foreground [overflow-wrap:anywhere]">{text}</p>
        </Dialog>
      )}
    </div>
  );
}
