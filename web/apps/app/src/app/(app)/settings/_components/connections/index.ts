import type { ComponentType } from "react";
import { CONNECTION_KIND_FACTS, type ConnectionStatusResponse, type ConnectionWire } from "@magpie/schema";

import type { ListedConnectionKind } from "@/app/_lib/connection-kinds";
import type { ConnectionDrawerProps } from "../../_lib/connection-drawer";
import { llmDefaultModel, llmHost } from "../../_lib/connections/llm-connection-form";
import { LlmConnectionDrawer } from "./llm-connection-drawer";
import { SlackConnectionDrawer } from "./slack-connection-drawer";

export const COLUMN = {
  /** How its last check went, the same for every kind. */
  STATUS: "status",
  /** Text from the connection and its status, below md folded under the name. */
  TEXT: "text",
} as const;

export const STATUS_COLUMN = { type: COLUMN.STATUS } as const;

/** One of a kind's own columns: its header, its text from the connection and
 * its last read status, and its cell's look. */
export type TextColumn = {
  type: typeof COLUMN.TEXT;
  key: string;
  header: string;
  text: (connection: ConnectionWire, status: ConnectionStatusResponse | undefined) => string;
  className: string;
};

export type ConnectionColumn = typeof STATUS_COLUMN | TextColumn;

/** What a kind's Settings page shows (`ConnectionsList`): its columns in
 * order, the status column among them, and its drawer, pinned to its kind.
 * Its words are its `CONNECTION_KINDS_WEB` entry. */
export type ConnectionPage<K extends ListedConnectionKind> = {
  columns: readonly ConnectionColumn[];
  Drawer: ComponentType<ConnectionDrawerProps<K>>;
};

export const CONNECTION_PAGES: { [K in ListedConnectionKind]: ConnectionPage<K> } = {
  llm: {
    columns: [
      {
        type: COLUMN.TEXT,
        key: "address",
        header: "Address",
        text: (connection) => llmHost(connection),
        className: "max-w-xs font-mono text-[13px]",
      },
      STATUS_COLUMN,
      {
        type: COLUMN.TEXT,
        key: "model",
        header: "Default model",
        text: (connection) => llmDefaultModel(connection),
        className: "max-w-48",
      },
    ],
    Drawer: LlmConnectionDrawer,
  },
  slack: {
    columns: [STATUS_COLUMN],
    Drawer: SlackConnectionDrawer,
  },
};

/** The column naming the account a connection's last check reached (a Slack
 * workspace), headed by what the contract calls one (`accountNoun`). */
const ACCOUNT_COLUMN_KEY = "account";

/** A kind's columns as its list shows them: the account column first when the
 * contract names what one account is called, then its own. */
export function columnsOf(kind: ListedConnectionKind): readonly ConnectionColumn[] {
  const noun = CONNECTION_KIND_FACTS[kind].accountNoun;
  const own = CONNECTION_PAGES[kind].columns;
  if (noun === null) return own;
  const account: TextColumn = {
    type: COLUMN.TEXT,
    key: ACCOUNT_COLUMN_KEY,
    header: noun.charAt(0).toUpperCase() + noun.slice(1),
    text: (_connection, status) => status?.service_name ?? "",
    className: "max-w-xs",
  };
  return [account, ...own];
}
