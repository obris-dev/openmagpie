"use client";

import { ArrowTopRightOnSquareIcon } from "@heroicons/react/20/solid";
import { webRoutes } from "@magpie/api-utils";
import type { OpenBowerSignalWire } from "@magpie/schema";
import { Button, FormField, MetaLine, Select, formatCount, type SelectOption } from "@magpie/ui";

import { OutboundLink } from "../../../_components/outbound-link";
import { SEND_TO } from "./send-to-field";
import { UNREAD, type Unread } from "./use-saved-list";

/** The Send to choice that opens Import signal rather than picking one. */
const IMPORT_SIGNAL = "import";

/** What Send to says, beside Retry, when the list couldn't be read (Import
 * signal still works), or when only the step's own signal, past the pages
 * read, couldn't (the list still shows). */
const UNREAD_WORDS = {
  [UNREAD.LIST]: "Couldn't load your saved signals.",
  [UNREAD.PICKED]: "Couldn't load the saved signal this step sends to.",
} as const;

/** A signal's columns, counted ("1 column", "5 columns"). */
export function columnCount(signal: OpenBowerSignalWire): string {
  const count = signal.columns?.length ?? 0;
  return `${formatCount(count)} ${count === 1 ? "column" : "columns"}`;
}

/** Where an OpenBower step sends: one of the account's saved signals, each
 * with how many columns it has. Import signal opens Settings | OpenBower in
 * a new tab with Import open (`onImport`); the signal saved there is picked
 * here once read. A picked one shows its columns and a way to edit it. */
export function SignalSendToField({
  value,
  saved,
  unread,
  onChoose,
  onImport,
  onRetry,
  error,
  id,
  autoFocus,
}: {
  value: string | null;
  saved: OpenBowerSignalWire[];
  unread: Unread | null;
  /** A listed signal picked (itself, so its columns come with it). */
  onChoose: (signal: OpenBowerSignalWire) => void;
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
      value: IMPORT_SIGNAL,
      label: "Import signal",
      description: "Opens Settings in a new tab",
      icon: ArrowTopRightOnSquareIcon,
      // A line between the saved signals and Import, when there are any.
      divided: saved.length > 0,
    },
  ];
  return (
    <>
      <FormField label={SEND_TO} htmlFor={id} error={error}>
        <Select
          id={id}
          label={SEND_TO}
          autoFocus={autoFocus}
          value={value}
          options={options}
          // Until its signal is read, a picked one is named only as that.
          placeholder={value ? "Saved signal" : "Choose a signal"}
          invalid={Boolean(error)}
          onChange={(choice) => {
            if (choice === IMPORT_SIGNAL) return onImport();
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
            {UNREAD_WORDS[unread]}
          </p>
          <Button type="button" variant="outline" size="sm" onClick={onRetry}>
            Retry
          </Button>
        </div>
      )}
      {picked && (
        <MetaLine
          className="-mt-4 text-xs text-muted"
          items={[
            { key: "columns", content: columnCount(picked) },
            {
              key: "edit",
              content: (
                <OutboundLink href={webRoutes.settingsOpenBowerSignalEdit(picked.id)} className="text-accent">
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
