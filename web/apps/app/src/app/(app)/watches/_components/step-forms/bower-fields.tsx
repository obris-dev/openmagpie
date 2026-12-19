"use client";

import { openbowerSignalActions, webRoutes } from "@magpie/api-utils";
import type { OpenBowerSignalWire } from "@magpie/schema";

import { onSignalSaved } from "@/app/_lib/signal-channel";
import { BOWER_FIELD, withSignal, type BowerValues } from "../../_lib/step-forms";
import { CadenceFields } from "./cadence-fields";
import { ColumnsField } from "./columns-field";
import { SignalSendToField } from "./signal-send-to-field";
import { useSavedList, type SavedSource } from "./use-saved-list";
import type { FieldsProps } from "./view";

/** Where saved signals come from. */
const SIGNALS: SavedSource<OpenBowerSignalWire> = {
  list: openbowerSignalActions.list,
  get: openbowerSignalActions.get,
  onSaved: onSignalSaved,
};

/** An OpenBower step's fields: the saved signal it sends to, then (once one
 * is picked) the signal's columns it fills, and when (`CadenceFields`). */
export function BowerFields({ values, onChange, errors, idPrefix, autoFocus, watchId, place }: FieldsProps<BowerValues>) {
  const id = (field: string) => `${idPrefix}-${field}`;
  // One made in Settings (Import) comes from the read that holds it, so its
  // columns are known here even before `saved` shows it.
  const { saved, unread, retry, openedNew, choseOther, replace } = useSavedList(SIGNALS, values.signalId, (signal) =>
    onChange(withSignal(values, signal)),
  );
  const signal = saved.find((one) => one.id === values.signalId) ?? null;

  function openImport() {
    openedNew();
    window.open(webRoutes.settingsOpenBowerImport, "_blank", "noopener");
  }

  return (
    <div className="flex flex-col gap-6">
      <SignalSendToField
        value={values.signalId}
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
      <CadenceFields
        values={values}
        onChange={(cadence) => onChange({ ...values, ...cadence })}
        errors={errors}
        idPrefix={idPrefix}
      />
    </div>
  );
}
