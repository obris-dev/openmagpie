import { cn, formatCount } from "@magpie/ui";

import { ABOVE_ROW_LINK } from "@/app/_lib/row-link";

/** A "Show all" / "+N more" toggle's look, above a row's stretched link (a
 * run's row opens its drawer), so it stays clickable. */
export const TOGGLE_CLASS = cn(ABOVE_ROW_LINK, "text-accent hover:underline disabled:opacity-60");

/** "Show all N" / "Show fewer" under a list cut short, opening the rest in
 * place: named for a screen reader by what it opens ("Show all 12 of What it
 * sent", the words after the count unseen) and pointing at the list it opens.
 * `disabled` while the rest is being read. */
export function ShowAllToggle({
  open,
  total,
  label,
  controls,
  onToggle,
  disabled = false,
}: {
  open: boolean;
  total: number;
  label: string;
  controls: string;
  onToggle: () => void;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      aria-expanded={open}
      aria-controls={controls}
      onClick={onToggle}
      disabled={disabled}
      className={TOGGLE_CLASS}
    >
      {open ? "Show fewer" : `Show all ${formatCount(total)}`}
      <span className="sr-only"> of {label}</span>
    </button>
  );
}
