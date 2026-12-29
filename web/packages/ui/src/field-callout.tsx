import type { ReactNode } from "react";

export interface FieldCalloutProps {
  /** What a check found: inline content (it's set in a `<p>`). */
  children: ReactNode;
  /** The one action that applies it. */
  action?: ReactNode;
}

/** Under a field: something a check found about it, with the one action
 * that applies it (a hint line is a guess from the text). Its words on the
 * left, wrapping; the action at the right, centered against them; under
 * them only on the narrowest screens. */
export function FieldCallout({ children, action }: FieldCalloutProps) {
  return (
    <div
      role="status"
      className="flex items-center justify-between gap-3.5 rounded-sm border border-hairline bg-wash px-3 py-2.5 max-[340px]:flex-wrap"
    >
      <p className="min-w-0 flex-1 text-xs text-muted">{children}</p>
      {action && <div className="shrink-0">{action}</div>}
    </div>
  );
}
