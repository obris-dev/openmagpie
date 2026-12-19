import { openbowerSignalActions } from "@magpie/api-utils";
import { OpenBowerSignalInUseResponseSchema } from "@magpie/schema";

import type { ResourceKind } from "../../_lib/resource-kind";

/** A saved OpenBower signal as Settings shows it: its Used by, its delete
 * (only the copy saved here goes) and the code a delete refused while in use
 * carries (the contract's `error` literal). */
export const SIGNAL_RESOURCE: ResourceKind = {
  noun: { one: "signal", many: "signals" },
  usedBy: openbowerSignalActions.usedBy,
  remove: openbowerSignalActions.remove,
  inUseCode: OpenBowerSignalInUseResponseSchema.shape.error.unwrap().value,
  outcome: "The signal stays in OpenBower; only the copy saved here is deleted.",
};
