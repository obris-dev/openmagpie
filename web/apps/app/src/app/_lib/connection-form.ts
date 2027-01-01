import type { ConnectionWrite } from "@magpie/api-utils";
import { ConnectionInputSchema, type ConnectionKind, type ConnectionWire } from "@magpie/schema";

/** What every kind of connection's form and list share. */

/** How long a connection's name can be, from the contract. */
export const CONNECTION_NAME_MAX = ConnectionInputSchema.shape.name.unwrap().options[0].maxLength ?? undefined;

/** A connection as a list counts it. */
export const CONNECTION_NOUN = { one: "connection", many: "connections" } as const;

/** A saved setting read as text (masked secrets included); "" when it isn't one. */
export function settingText(settings: Record<string, unknown>, field: string): string {
  const value = settings[field];
  return typeof value === "string" ? value : "";
}

/** Make a saved connection of `kind` the default, its settings as just read
 * from the server (a masked key keeps the saved one), so nothing else
 * changes, nothing is checked, and an edit made elsewhere isn't undone. */
export function madeDefaultWrite(kind: ConnectionKind, connection: ConnectionWire): ConnectionWrite {
  return { kind, name: null, is_default: true, settings: connection.settings ?? {} };
}
