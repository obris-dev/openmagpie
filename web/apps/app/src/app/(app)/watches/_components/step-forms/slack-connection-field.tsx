"use client";

import { useEffect, useEffectEvent } from "react";
import { ArrowTopRightOnSquareIcon } from "@heroicons/react/20/solid";
import { CONNECTION_KIND_FACTS, ConnectionKindSchema } from "@magpie/schema";
import { FormField, MetaLine, Select, type SelectOption } from "@magpie/ui";

import { RESOURCE_KINDS } from "@/app/_lib/resource-kinds";
import { OutboundLink } from "../../../_components/outbound-link";
import { ReadFailed } from "../../../_components/read-failed";
import { UNREAD, unreadWords, useSavedList } from "./use-saved-list";

/** The choice that opens New Slack connection rather than picking one. */
const NEW_CONNECTION = "new";

const SLACK = RESOURCE_KINDS.slack_connection;

/** A Slack connection as named here: "Slack connection". */
const ONE = `${CONNECTION_KIND_FACTS[ConnectionKindSchema.enum.slack].label} ${SLACK.noun.one}`;

/** What the field is labelled. */
const CONNECTION = "Connection";

/** The Slack connection a step posts through: one of the account's, by name.
 * New Slack connection opens Settings | Slack in a new tab (the step stays as
 * typed); the one made there is picked here once read, and coming back to
 * this tab reads the list again. A new step starts on the account's one
 * Slack connection when it has only one. The label's line links to edit the
 * one picked. */
export function SlackConnectionField({
  value,
  onChange,
  error,
  id,
  autoFocus,
}: {
  value: string | null;
  onChange: (connectionId: string) => void;
  error?: string;
  id: string;
  autoFocus: boolean;
}) {
  const { saved, unread, retry, openedNew, choseOther } = useSavedList(SLACK, value, (connection) =>
    onChange(connection.id),
  );
  const picked = value ? saved.find((connection) => connection.id === value) : undefined;

  // The only choice there is, picked for a step that has none.
  const pickOnly = useEffectEvent((only: string) => {
    if (value === null) onChange(only);
  });
  const only = saved.length === 1 ? saved[0]!.id : null;
  useEffect(() => {
    if (only) pickOnly(only);
  }, [only]);

  function openNew() {
    openedNew();
    window.open(SLACK.routes.make, "_blank", "noopener");
  }

  const options: SelectOption<string>[] = [
    ...saved.map((connection) => ({ value: connection.id, label: connection.name })),
    {
      value: NEW_CONNECTION,
      label: `New ${ONE}`,
      description: "Opens Settings in a new tab",
      icon: ArrowTopRightOnSquareIcon,
      divided: saved.length > 0,
    },
  ];
  return (
    <>
      <FormField
        label={CONNECTION}
        htmlFor={id}
        error={error}
        actions={
          picked && (
            <MetaLine
              items={[
                {
                  key: "edit",
                  content: (
                    <OutboundLink href={SLACK.routes.edit(picked.id)} className="text-accent">
                      Edit in Settings
                    </OutboundLink>
                  ),
                },
              ]}
            />
          )
        }
      >
        <Select
          id={id}
          label={CONNECTION}
          autoFocus={autoFocus}
          value={value}
          options={options}
          // Until its connection is read, a picked one is named only as that.
          placeholder={value ? ONE : "Choose a connection"}
          invalid={Boolean(error)}
          onChange={(choice) => {
            if (choice === NEW_CONNECTION) return openNew();
            choseOther();
            onChange(choice);
          }}
        />
      </FormField>
      {unread === UNREAD.GONE ? (
        <p role="alert" className="-mt-4 text-sm text-danger">
          {unreadWords(SLACK.noun, unread)}
        </p>
      ) : (
        unread && <ReadFailed words={unreadWords(SLACK.noun, unread)} onRetry={retry} className="-mt-4" />
      )}
    </>
  );
}
