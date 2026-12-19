import type { ApiResult } from "@magpie/api-utils";
import type { ResourceUsedByResponse } from "@magpie/schema";

/** How a kind's Used by is read: its first page, or the page after a cursor. */
export type UsedByReader = (id: string, after?: string | null) => Promise<ApiResult<ResourceUsedByResponse>>;

/** A kind of thing a step can point at (a saved webhook, a saved signal), as
 * the app works with it everywhere: what it's called, how a list of them and
 * one are read, its Used by, how it's deleted and the code a delete refused
 * while in use carries, the word between tabs that one was saved, and where
 * it's made and edited in Settings. One constant per kind, in one table
 * (`resource-kinds.ts`, as the server's `_KIND_SPECS`), handed whole to what
 * needs it (Send to, Used by, the in-use delete, Settings' links), so a
 * hook's dependency never changes and a new kind is one entry. */
export type ResourceKind<T extends { id: string } = { id: string }> = {
  noun: { one: string; many: string };
  list: (after: string | null) => Promise<ApiResult<{ items?: T[] | null; next_cursor?: string | null }>>;
  get: (id: string) => Promise<ApiResult<T>>;
  usedBy: UsedByReader;
  remove: (id: string) => Promise<ApiResult<unknown>>;
  inUseCode: string;
  /** What its delete question says happens (`DeleteQuestion`'s, "This can't
   * be undone." when left out). */
  outcome?: string;
  /** Word between this app's tabs that one was saved (`created` when new). */
  channel: {
    announce: (saved: { id: string; created: boolean }) => void;
    on: (heard: (saved: { id: string; created: boolean }) => void) => () => void;
  };
  /** Its Settings page; that page with its make drawer open (`makeParam` in
   * the address: New webhook, Import signal); and with one's drawer open. */
  routes: { page: string; make: string; makeParam: string; edit: (id: string) => string };
};
