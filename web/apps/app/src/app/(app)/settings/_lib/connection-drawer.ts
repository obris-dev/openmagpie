import type { ConnectionStatusResponse, ConnectionWire } from "@magpie/schema";

import type { ListedConnectionKind } from "@/app/_lib/connection-kinds";

/** What a connection kind's drawer is given by its Settings list
 * (`ConnectionsList`), the same for every kind; a kind reads what it needs.
 * `kind` is the list's kind, pinned per drawer (`CONNECTION_PAGES`), so a
 * drawer reads its resource, save channel and area from it. */
export type ConnectionDrawerProps<K extends ListedConnectionKind = ListedConnectionKind> = {
  kind: K;
  open: boolean;
  onClose: () => void;
  afterLeave: () => void;
  /** The connection to edit; none for a new one. */
  connection?: ConnectionWire;
  /** The edited connection's status as last read (an LLM's reported models);
   * null for a new one, or when it wasn't read. */
  status: ConnectionStatusResponse | null;
  /** The account has none of this kind yet (a new one of a kind that keeps a
   * default is the default). */
  first: boolean;
  onSaved: () => void;
  /** The connection was deleted elsewhere (a save or its Used by found it
   * gone): the list closes this and says so. */
  onGone: () => void;
};
