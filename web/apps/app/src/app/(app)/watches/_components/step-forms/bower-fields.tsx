"use client";

import { RESOURCE_KINDS } from "@/app/_lib/resource-kinds";
import {
  BOWER_FIELD,
  NEW_SIGNAL_START,
  SIGNAL_MADE_ID,
  madeWhen,
  stepSaveOf,
  withNewSignal,
  withSignal,
  type BowerValues,
} from "../../_lib/step-forms";
import { CadenceFields } from "./cadence-fields";
import { ColumnsField } from "./columns-field";
import { NewSignalFields } from "./new-signal-fields";
import { SignalSendToField } from "./signal-send-to-field";
import { useSavedList } from "./use-saved-list";
import type { FieldsProps } from "./view";

/** An OpenBower step's fields: the saved signal it sends to, then (once one
 * is picked) the signal's columns it fills, and when (`CadenceFields`); or a
 * new signal made from the step when it's saved, its name and columns, and
 * when (shown once its starting columns are read: nothing to time before). */
export function BowerFields({ values, onChange, errors, idPrefix, autoFocus, watchId, place, onGone }: FieldsProps<BowerValues>) {
  const id = (field: string) => `${idPrefix}-${field}`;
  // One made in Settings (Import) comes from the read that holds it, so its
  // columns are known here even before `saved` shows it.
  const { saved, unread, retry, openedNew, choseOther, replace } = useSavedList(RESOURCE_KINDS.openbower_signal, values.signalId, (signal) =>
    onChange(withSignal(values, signal)),
  );
  const signal = saved.find((one) => one.id === values.signalId) ?? null;

  function openImport() {
    openedNew();
    window.open(RESOURCE_KINDS.openbower_signal.routes.make, "_blank", "noopener");
  }

  return (
    <div className="flex flex-col gap-6">
      <SignalSendToField
        value={values.signalId}
        newSignal={values.newSignal !== null}
        // The drawer's own button: Save step on a saved step, Add step on a new one.
        madeWhen={madeWhen(stepSaveOf(place.stepId !== undefined))}
        madeId={id(SIGNAL_MADE_ID)}
        onNewSignal={() => {
          choseOther();
          onChange(withNewSignal(values));
        }}
        saved={saved}
        unread={unread}
        onChoose={(picked) => {
          choseOther();
          onChange(withSignal(values, picked));
        }}
        onImport={openImport}
        onRetry={retry}
        error={errors[BOWER_FIELD.SIGNAL_ID]}
        id={id(BOWER_FIELD.SIGNAL_ID)}
        autoFocus={autoFocus}
      />
      {signal && (
        // Its own per signal: another signal's refresh line or search never shows under this one.
        <ColumnsField
          key={signal.id}
          signal={signal}
          rows={values.rows}
          setRows={(rows) => onChange({ ...values, rows })}
          errors={errors}
          idPrefix={idPrefix}
          watchId={watchId}
          place={place}
          onRefreshed={(columns) => replace({ ...signal, columns })}
          onGone={retry}
        />
      )}
      {values.newSignal && (
        <NewSignalFields
          signal={values.newSignal}
          onChange={(newSignal) => onChange({ ...values, newSignal })}
          onGone={onGone}
          errors={errors}
          idPrefix={idPrefix}
          watchId={watchId}
          place={place}
        />
      )}
      {(!values.newSignal || values.newSignal.start === NEW_SIGNAL_START.READY) && (
        <CadenceFields
          values={values}
          onChange={(cadence) => onChange({ ...values, ...cadence })}
          errors={errors}
          idPrefix={idPrefix}
        />
      )}
    </div>
  );
}
