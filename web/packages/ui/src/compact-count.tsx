import { formatCompactCount, formatCount } from "./number-format";

/** A count in its short form ("12K"), with the exact number on hover and for
 * screen readers; below 10,000 it's just the number ("4,821"). */
export function CompactCount({ n, className }: { n: number; className?: string }) {
  const short = formatCompactCount(n);
  const exact = formatCount(n);
  if (short === exact) return <span className={className}>{exact}</span>;
  return (
    <span className={className} title={exact}>
      <span aria-hidden>{short}</span>
      <span className="sr-only">{exact}</span>
    </span>
  );
}
