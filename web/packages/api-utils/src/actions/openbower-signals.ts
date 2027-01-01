import {
  OpenBowerSignalCreateSchema,
  OpenBowerSignalEditSchema,
  OpenBowerSignalImportSchema,
  OpenBowerSignalListResponseSchema,
  OpenBowerSignalMutationResponseSchema,
  OpenBowerSignalWireSchema,
  ResourceUsedByResponseSchema,
} from "@magpie/schema";
import type { z } from "zod";

import { http } from "../request";
import { LIST_PAGE, USED_BY_PAGE, apiRoutes, pageAfter } from "../routes";

/** A create: its name and columns, made in OpenBower. The contract's input shape. */
export type OpenBowerSignalCreateWrite = z.input<typeof OpenBowerSignalCreateSchema>;

/** An import: its name and webhook URL. The contract's input shape. */
export type OpenBowerSignalImportWrite = z.input<typeof OpenBowerSignalImportSchema>;

/** An edit: only what changes (a name, a rotated webhook URL); what's left
 * out stays. The contract's input shape. */
export type OpenBowerSignalEditWrite = z.input<typeof OpenBowerSignalEditSchema>;

/** One function per saved-signal endpoint, on the request funnel. The list
 * is a keyset page: pass the previous page's `next_cursor` as `after`. */
export const openbowerSignalActions = {
  list: (after?: string | null) =>
    http.get(pageAfter(apiRoutes.openbowerSignals.index, after, LIST_PAGE), OpenBowerSignalListResponseSchema),
  get: (id: string) => http.get(apiRoutes.openbowerSignals.detail(id), OpenBowerSignalWireSchema),
  /** Make a signal in OpenBower with the account's connection and save it;
   * no usable connection is the coded 409. */
  create: (signal: OpenBowerSignalCreateWrite) =>
    http.post(apiRoutes.openbowerSignals.index, OpenBowerSignalMutationResponseSchema, signal),
  /** Save an existing signal by its webhook URL; the server reads its
   * columns from OpenBower as it does, refusing a URL that isn't a signal's. */
  importSignal: (signal: OpenBowerSignalImportWrite) =>
    http.post(apiRoutes.openbowerSignals.import, OpenBowerSignalMutationResponseSchema, signal),
  /** A partial edit: only what changes is sent. */
  update: (id: string, edit: OpenBowerSignalEditWrite) =>
    http.patch(apiRoutes.openbowerSignals.detail(id), OpenBowerSignalMutationResponseSchema, edit),
  /** Its columns read again from OpenBower. */
  refresh: (id: string) => http.post(apiRoutes.openbowerSignals.refresh(id), OpenBowerSignalMutationResponseSchema, {}),
  /** Delete the copy saved here (it stays in OpenBower); refused (409
   * `openbower_signal_in_use`, a `ResourceInUseResponse`) while a step sends to it, the refusal's body on the error. */
  remove: (id: string) => http.delete(apiRoutes.openbowerSignals.detail(id)),
  /** The watches with a step that sends to it, newest first, each with how
   * many of its steps do: how many in all and the first few; with `after` (a
   * page's `next_cursor`), the next page of the rest, at the server's largest
   * page. */
  usedBy: (id: string, after?: string | null) =>
    http.get(
      pageAfter(apiRoutes.openbowerSignals.usedBy(id), after, after ? USED_BY_PAGE : {}),
      ResourceUsedByResponseSchema,
    ),
};
