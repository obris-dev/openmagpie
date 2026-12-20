"use client";

import { ArrowTopRightOnSquareIcon, PlusIcon } from "@heroicons/react/20/solid";
import type { OpenBowerSignalWire } from "@magpie/schema";
import { Button, FormField, MetaLine, Select, formatCount, type SelectOption } from "@magpie/ui";

import { SIGNAL_RESOURCE } from "@/app/_lib/resource-kinds";
import { OutboundLink } from "../../../_components/outbound-link";
import { SEND_TO } from "./send-to-field";
import { unreadWords, type Unread } from "./use-saved-list";

/** The Send to choice that opens Import signal rather than picking one. */
const IMPORT_SIGNAL = "import";
/** The Send to choice that makes a new signal from the step when it's saved. */
const NEW_SIGNAL = "new";

/** A signal's columns, counted ("1 column", "5 columns"). */
export function columnCount(signal: OpenBowerSignalWire): string {
  const count = signal.columns?.length ?? 0;
  return `${formatCount(count)} ${count === 1 ? "column" : "columns"}`;
}

/** Where an OpenBower step sends: one of the account's saved signals, each
 * with how many columns it has, or a new signal made from this step's
 * columns when it's saved (`onNewSignal`; `madeWhen` says when, under the
 * field, at `madeId`). Import signal opens Settings | OpenBower in a new tab
 * with Import open (`onImport`); the signal saved there is picked here once
 * read. A picked one shows its columns and a way to edit it. */
export function SignalSendToField({
  value,
  newSignal,
  madeWhen,
  madeId,
  saved,
  unread,
  onChoose,
  onNewSignal,
  onImport,
  onRetry,
  error,
  id,
  autoFocus,
}: {
  value: string | null;
  /** New signal is the choice. */
  newSignal: boolean;
  madeWhen: string;
  madeId: string;
  saved: OpenBowerSignalWire[];
  unread: Unread | null;
  /** A listed signal picked (itself, so its columns come with it). */
  onChoose: (signal: OpenBowerSignalWire) => void;
  onNewSignal: () => void;
  onImport: () => void;
  onRetry: () => void;
  error?: string;
  id: string;
  autoFocus: boolean;
}) {
  const picked = saved.find((signal) => signal.id === value);
  const options: SelectOption<string>[] = [
    ...saved.map((signal) => ({ value: signal.id, label: signal.name, aside: columnCount(signal) })),
    {
      value: NEW_SIGNAL,
      label: "New signal",
      description: madeWhen,
      icon: PlusIcon,
      // A line between the saved signals and the two ways to get another, when there are any.
      divided: saved.length > 0,
    },
    { value: IMPORT_SIGNAL, label: "Import signal", description: "Opens Settings in a new tab", icon: ArrowTopRightOnSquareIcon },
  ];
  return (
    <>
      <FormField label={SEND_TO} htmlFor={id} error={error}>
        <Select
          id={id}
          label={SEND_TO}
          autoFocus={autoFocus}
          value={newSignal ? NEW_SIGNAL : value}
          options={options}
          // Until its signal is read, a picked one is named only as that.
          placeholder={value ? "Saved signal" : "Choose a signal"}
          invalid={Boolean(error)}
          onChange={(choice) => {
            if (choice === IMPORT_SIGNAL) return onImport();
            if (choice === NEW_SIGNAL) return onNewSignal();
            const signal = saved.find((one) => one.id === choice);
            if (!signal) throw new Error(`Send to offered signal ${choice}, which isn't listed`);
            onChoose(signal);
          }}
        />
      </FormField>
      {unread && (
        // As a list's failed page reads (ListFooter): what's wrong, and Retry.
        <div className="-mt-4 flex items-center justify-between gap-3 text-xs">
          <p role="alert" className="text-danger">
            {unreadWords(SIGNAL_RESOURCE.noun, unread)}
          </p>
          <Button type="button" variant="outline" size="sm" onClick={onRetry}>
            Retry
          </Button>
        </div>
      )}
      {newSignal && (
        <p id={madeId} className="-mt-4 text-xs text-muted">
          {madeWhen}
        </p>
      )}
      {picked && (
        <MetaLine
          className="-mt-4 text-xs text-muted"
          items={[
            { key: "columns", content: columnCount(picked) },
            {
              key: "edit",
              content: (
                <OutboundLink href={SIGNAL_RESOURCE.routes.edit(picked.id)} className="text-accent">
                  Edit in Settings
                </OutboundLink>
              ),
            },
          ]}
        />
      )}
    </>
  );
}
