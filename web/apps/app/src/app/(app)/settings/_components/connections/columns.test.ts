import { describe, expect, it } from "vitest";
import type { ConnectionStatusResponse, ConnectionWire } from "@magpie/schema";

import { CONNECTION_KINDS_WEB, isListedConnectionKind } from "@/app/_lib/connection-kinds";
import { COLUMN, columnsOf } from ".";

const LISTED = Object.keys(CONNECTION_KINDS_WEB).filter(isListedConnectionKind);

describe("a connection kind's columns", () => {
  it("has one status column and its other columns' keys once each", () => {
    for (const kind of LISTED) {
      const columns = columnsOf(kind);
      expect(columns.filter((column) => column.type === COLUMN.STATUS)).toHaveLength(1);
      const keys = columns.flatMap((column) => (column.type === COLUMN.TEXT ? [column.key] : []));
      expect(new Set(keys).size).toBe(keys.length);
    }
  });

  it("leads with the account a check reached, headed by what the contract calls one", () => {
    const [account] = columnsOf("slack");
    expect(account?.type).toBe(COLUMN.TEXT);
    if (account?.type !== COLUMN.TEXT) return;
    expect(account.header).toBe("Workspace");
    const connection = { id: "c1", kind: "slack", settings: {} } as unknown as ConnectionWire;
    const status = { service_name: "Example Team" } as unknown as ConnectionStatusResponse;
    expect(account.text(connection, status)).toBe("Example Team");
    expect(account.text(connection, undefined)).toBe("");
  });

  it("has no account column for a kind the contract names no account for", () => {
    expect(columnsOf("llm").map((column) => (column.type === COLUMN.TEXT ? column.key : column.type))).toEqual([
      "address",
      COLUMN.STATUS,
      "model",
    ]);
  });
});
