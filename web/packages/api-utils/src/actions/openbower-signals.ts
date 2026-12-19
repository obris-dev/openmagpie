import {
  OpenBowerSignalEditSchema,
  OpenBowerSignalImportSchema,
  OpenBowerSignalListResponseSchema,
  OpenBowerSignalMutationResponseSchema,
  OpenBowerSignalWireSchema,
} from "@magpie/schema";
import type { z } from "zod";

import { http } from "../request";
import { LIST_PAGE, apiRoutes, pageAfter } from "../routes";

/** An import: its name and webhook URL. The contract's input shape. */
export type SignalWrite = z.input<typeof OpenBowerSignalImportSchema>;

/** An edit: only what changes (a name, a rotated webhook URL); what's left
 * out stays. The contract's input shape. */
export type SignalEdit = z.input<typeof OpenBowerSignalEditSchema>;

/** One function per saved-signal endpoint, on the request funnel. The list
 * is a keyset page: pass the previous page's `next_cursor` as `after`. */
export const openbowerSignalActions = {
  list: (after?: string | null) =>
    http.get(pageAfter(apiRoutes.openbowerSignals.index, after, LIST_PAGE), OpenBowerSignalListResponseSchema),
  get: (id: string) => http.get(apiRoutes.openbowerSignals.detail(id), OpenBowerSignalWireSchema),
  /** Save a signal by its webhook URL; the server reads its columns from
   * OpenBower as it does, refusing a URL that isn't a signal's. */
  importSignal: (signal: SignalWrite) =>
    http.post(apiRoutes.openbowerSignals.index, OpenBowerSignalMutationResponseSchema, signal),
  /** A partial edit: only what changes is sent. */
  update: (id: string, edit: SignalEdit) =>
    http.patch(apiRoutes.openbowerSignals.detail(id), OpenBowerSignalMutationResponseSchema, edit),
  /** Its columns read again from OpenBower. */
  refresh: (id: string) => http.post(apiRoutes.openbowerSignals.refresh(id), OpenBowerSignalMutationResponseSchema, {}),
  remove: (id: string) => http.delete(apiRoutes.openbowerSignals.detail(id)),
};
