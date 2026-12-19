"use client";

import { useState } from "react";
import { openbowerSignalActions, webRoutes } from "@magpie/api-utils";
import type { OpenBowerSignalColumn, OpenBowerSignalWire } from "@magpie/schema";

import { onSignalSaved } from "@/app/_lib/signal-channel";
import { BOWER_FIELD, rowsForSignal, type BowerValues } from "../../_lib/step-forms";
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
  const { saved, unread, retry, openedNew, choseOther } = useSavedList(SIGNALS, values.signalId, (signalId) =>
    choose(signalId),
  );
  // The picked signal's columns as Refresh columns last read them, until the
  // list is read again with them.
  const [refreshed, setRefreshed] = useState<{ id: string; columns: OpenBowerSignalColumn[] } | null>(null);
  const listed = saved.find((signal) => signal.id === values.signalId);
  const signal =
    listed && refreshed?.id === listed.id ? { ...listed, columns: refreshed.columns } : (listed ?? null);

  /** Another signal: the rows for columns it shares (by key) are kept. */
  function choose(signalId: string) {
    const next = saved.find((one) => one.id === signalId);
    onChange({ ...values, signalId, rows: next ? rowsForSignal(values.rows, next.columns ?? []) : values.rows });
  }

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
        onChoose={(signalId) => {
          choseOther();
          choose(signalId);
        }}
        onImport={openImport}
        onRetry={retry}
        error={errors[BOWER_FIELD.SIGNAL_ID]}
        id={id(BOWER_FIELD.SIGNAL_ID)}
        autoFocus={autoFocus}
      />
      {signal && (
        <ColumnsField
          signal={signal}
          rows={values.rows}
          setRows={(rows) => onChange({ ...values, rows })}
          errors={errors}
          idPrefix={idPrefix}
          watchId={watchId}
          place={place}
          onRefreshed={(columns) => {
            setRefreshed({ id: signal.id, columns });
            retry();
          }}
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
