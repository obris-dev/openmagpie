"use client";

import { Button, cn } from "@magpie/ui";

/** A read that failed (DESIGN.md, "A read that fails"), where its answer
 * would be: what couldn't be loaded, in red ("Couldn't load the fields."),
 * and Retry, which reads it again. The same in a form, a menu, a list's
 * footer and a dialog. */
export function ReadFailed({
  words,
  onRetry,
  retrying,
  className,
}: {
  words: string;
  onRetry: () => void;
  retrying?: boolean;
  className?: string;
}) {
  return (
    <div className={cn("flex items-center justify-between gap-3 text-sm", className)}>
      <p role="alert" className="text-danger">
        {words}
      </p>
      <Button type="button" variant="outline" size="sm" loading={retrying} onClick={onRetry} className="shrink-0">
        Retry
      </Button>
    </div>
  );
}
