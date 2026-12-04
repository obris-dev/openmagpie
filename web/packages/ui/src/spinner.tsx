import { ArrowPathIcon } from "@heroicons/react/24/outline";
import { cn } from "./cn";

/** An indeterminate spinner. Size via className (defaults to h-5 w-5);
 * pair it with visible text or a label, since the icon is aria-hidden. */
export function Spinner({ className }: { className?: string }) {
  return <ArrowPathIcon aria-hidden className={cn("h-5 w-5 animate-spin motion-reduce:animate-none", className)} />;
}
