import type { ApiResult } from "@magpie/api-utils";
import type { ResourceUsedByResponse } from "@magpie/schema";

/** How a kind's Used by is read: its first page, or the page after a cursor. */
export type UsedByReader = (id: string, after?: string | null) => Promise<ApiResult<ResourceUsedByResponse>>;

/** A kind of thing a step can point at (a saved webhook, a saved signal), as
 * Settings shows it: what it's called, how its Used by is read, how it's
 * deleted and the code a delete refused while in use carries. One module
 * constant per kind (`WEBHOOK_RESOURCE`, `SIGNAL_RESOURCE`), handed whole to
 * the Used by tab and the in-use delete, so a hook's dependency never changes. */
export type ResourceKind = {
  noun: { one: string; many: string };
  usedBy: UsedByReader;
  remove: (id: string) => Promise<ApiResult<unknown>>;
  inUseCode: string;
  /** What its delete question says happens (`DeleteQuestion`'s, "This can't
   * be undone." when left out). */
  outcome?: string;
};
