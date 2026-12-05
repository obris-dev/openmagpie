import { cn } from "@magpie/ui";

export const PILL_TONE = { QUIET: "quiet", WARNING: "warning", DANGER: "danger" } as const;
export type PillTone = (typeof PILL_TONE)[keyof typeof PILL_TONE];

const TONE_CLASS: Record<PillTone, string> = {
  [PILL_TONE.QUIET]: "text-muted",
  [PILL_TONE.WARNING]: "text-warning",
  [PILL_TONE.DANGER]: "text-danger",
};

/** A short state label on a row or a page header (Active, Paused, ...). */
export function StatusPill({ label, tone }: { label: string; tone: PillTone }) {
  return (
    <span className={cn("shrink-0 rounded-full bg-wash px-2 py-0.5 text-xs font-medium", TONE_CLASS[tone])}>
      {label}
    </span>
  );
}
