import { StatusDot, Tooltip } from "@magpie/ui";

import type { ConnectionStatus } from "@/app/_lib/connection-status";
import { ReadFailed } from "../../_components/read-failed";

/** A connection's Status cell: its dot and word, the reason in a tooltip
 * (and read out). */
export function ConnectionStatusCell({ status }: { status: ConnectionStatus }) {
  return (
    <Tooltip content={status.reason}>
      <StatusDot label={status.label} tone={status.tone} />
      {status.reason && <span className="sr-only">: {status.reason}</span>}
    </Tooltip>
  );
}

/** Over a connection list whose statuses couldn't be read. */
export function StatusesReadFailed({ onRetry, retrying }: { onRetry: () => void; retrying: boolean }) {
  return (
    <ReadFailed
      words="Couldn't read how each connection's last check went."
      onRetry={onRetry}
      retrying={retrying}
      className="mb-4"
    />
  );
}
