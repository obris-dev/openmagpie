import type { ApiResult } from "@magpie/api-utils";
import type { ActionResourceKind, ResourceUsedByResponse } from "@magpie/schema";

/** How a kind's Used by is read: its first page, or the page after a cursor. */
export type UsedByReader = (id: string, after?: string | null) => Promise<ApiResult<ResourceUsedByResponse>>;

/** A kind of thing a step can point at (a saved webhook, a saved signal, an
 * LLM or a Slack connection), as
 * the app works with it everywhere: what it's called, how a list of them and
 * one are read, its Used by, how it's deleted, which of the server's
 * resource kinds it is (what a delete refused while in use names), the word between tabs that one was saved, and where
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
  /** Which resource kind it is to the server: a delete refused while in use
   * names it (`ResourceInUseResponse.kind`). */
  resourceKind: ActionResourceKind;
  /** What its delete question says happens (`DeleteQuestion`'s, "This can't
   * be undone." when left out). */
  outcome?: string;
  /** What a delete refused while in use asks first, before "then delete
   * this <noun>": the server's words for the kind (`_KIND_SPECS`'s
   * `in_use_fix`), without its closing "first". */
  inUseFix: string;
  /** What the last one's delete asks first while steps that name no record
   * still run on it (`last_in_use_fix`); none for a kind every step names. */
  lastInUseFix?: string;
  /** How a step uses one, for an empty Used by ("No watch sends to this
   * webhook", "No watch runs on this connection"). */
  usedByNone: string;
  /** Word between this app's tabs that one was saved (`created` when new). */
  channel: {
    announce: (saved: { id: string; created: boolean }) => void;
    on: (heard: (saved: { id: string; created: boolean }) => void) => () => void;
  };
  /** Its Settings page; that page with its make drawer open (`makeParam` in
   * the address: New webhook, Import signal); and with one's drawer open. */
  routes: { page: string; make: string; makeParam: string; edit: (id: string) => string };
};
