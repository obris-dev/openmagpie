import { watchActions } from "@magpie/api-utils";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { announceSignalSaved } from "@/app/_lib/signal-channel";
import {
  CONNECT_MAYBE_MADE,
  CONNECT_OUTCOME,
  STEP_SIGNAL_FIELD,
  connectOutcome,
  connectPlace,
  newSignalWrite,
  notSavedWords,
  stepSaveOf,
  withNotConnected,
  withSavedSignal,
  type BowerValues,
} from "../../_lib/step-forms";
import type { OwnSave } from "./view";

/** An OpenBower step's own save while New signal is picked (null: a plain
 * step save): the connect, which makes the signal in OpenBower, saves it in
 * Settings, then adds the step or points this one at it. Its answer, as
 * `connectOutcome` sorts it: saved (the signal announced, so Settings tabs
 * read again); maybe made (said, the page read again, as a step may have
 * landed); the signal saved and the step not (the form now points at that
 * signal, so saving again saves only the step); the connection can't make
 * it (said in the columns' place); the step or its watch deleted elsewhere
 * (the drawer closes and says so); refused (under the fields it's about). */
export const bowerSave: OwnSave<BowerValues> = (values) => {
  const signal = values.newSignal;
  if (!signal) return null;
  return async ({ watchId, place, apply }) => {
    const res = await watchActions.connectBower(watchId, { ...newSignalWrite(signal, values), ...connectPlace(place) });
    if (redirectIfUnauthenticated(res)) return { saved: false };
    const outcome = connectOutcome(res);
    switch (outcome.kind) {
      case CONNECT_OUTCOME.SAVED:
        announceSignalSaved({ id: outcome.signalId, created: true });
        return { saved: true };
      case CONNECT_OUTCOME.SAVED_UNREAD:
        // No id to announce: the page reads again all the same, and Settings when it's shown.
        return { saved: true };
      case CONNECT_OUTCOME.STARTING:
        throw new Error("bowerSave: a save was answered as a dry run");
      case CONNECT_OUTCOME.MAYBE_MADE:
        return { saved: false, error: CONNECT_MAYBE_MADE, refresh: true };
      case CONNECT_OUTCOME.NOT_SAVED:
        apply(withSavedSignal(values, outcome.refusal));
        announceSignalSaved({ id: outcome.refusal.signal_id, created: true });
        return { saved: false, status: notSavedWords(outcome.refusal, stepSaveOf(place.stepId !== undefined)) };
      case CONNECT_OUTCOME.GONE:
        return { saved: false, gone: true };
      case CONNECT_OUTCOME.NOT_CONNECTED:
        apply(withNotConnected(values, outcome.failure));
        // The line that says so stands in for the name and columns.
        return { saved: false, focus: STEP_SIGNAL_FIELD.LINE };
      case CONNECT_OUTCOME.REFUSED:
        return { saved: false, fields: outcome.fields, error: outcome.other ?? undefined };
    }
  };
};
