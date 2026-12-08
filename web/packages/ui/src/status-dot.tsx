import { cn } from "./cn";

export const STATUS_TONE = { POSITIVE: "positive", NEUTRAL: "neutral", WARNING: "warning", DANGER: "danger" } as const;
export type StatusTone = (typeof STATUS_TONE)[keyof typeof STATUS_TONE];

const DOT: Record<StatusTone, string> = {
  [STATUS_TONE.POSITIVE]: "bg-success",
  [STATUS_TONE.NEUTRAL]: "bg-faint",
  [STATUS_TONE.WARNING]: "bg-warning-edge",
  [STATUS_TONE.DANGER]: "bg-danger",
};

/** A state as a colored dot and a plain word ("● Active"), the way a list
 * row or a detail field reads it. The word carries the meaning; the dot only
 * helps scanning. */
export function StatusDot({ label, tone, className }: { label: string; tone: StatusTone; className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-1.5 whitespace-nowrap align-top text-sm text-foreground", className)}>
      <span aria-hidden className={cn("h-1.5 w-1.5 shrink-0 rounded-full", DOT[tone])} />
      {label}
    </span>
  );
}
