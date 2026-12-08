"use client";

import { useEffect, useRef, useState } from "react";
import { cn } from "@magpie/ui";

/** Text that can run long (a log step's line, a response), cut at four
 * lines with "Show more" to open the rest in place and "Show less" to fold
 * it back (DESIGN.md, "Many of a thing in a small space": never a scroll
 * box). The toggle shows only when the text is cut: it measures, and again
 * when its width changes. */
export function ClampedText({ text, className }: { text: string; className?: string }) {
  const box = useRef<HTMLParagraphElement>(null);
  const [open, setOpen] = useState(false);
  const [cut, setCut] = useState(false);

  useEffect(() => {
    const el = box.current;
    if (!el || open) return;
    const measure = () => setCut(el.scrollHeight > el.clientHeight + 1);
    const resized = new ResizeObserver(measure);
    resized.observe(el);
    return () => resized.disconnect();
  }, [open, text]);

  return (
    <div>
      <p
        ref={box}
        className={cn("[overflow-wrap:anywhere]", !open && "line-clamp-4", className)}
      >
        {text}
      </p>
      {(cut || open) && (
        <button
          type="button"
          aria-expanded={open}
          onClick={() => setOpen(!open)}
          className="mt-1 text-sm text-accent hover:underline"
        >
          {open ? "Show less" : "Show more"}
        </button>
      )}
    </div>
  );
}
