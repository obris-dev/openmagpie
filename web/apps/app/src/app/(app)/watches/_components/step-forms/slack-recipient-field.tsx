"use client";

import { useEffect, useState } from "react";
import { RESULT, connectionActions } from "@magpie/api-utils";
import { CheckIcon, ChevronDownIcon } from "@heroicons/react/16/solid";
import type { SlackChannel, SlackUser } from "@magpie/schema";
import { FormField, Highlight, Input, SearchMenu, cn, fieldClasses, fieldMessageId, type SearchMenuChoice } from "@magpie/ui";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { RESOURCE_KINDS } from "@/app/_lib/resource-kinds";
import { OutboundLink } from "../../../_components/outbound-link";
import { ReadFailed } from "../../../_components/read-failed";
import { RECIPIENT_KIND, RECIPIENT_KINDS, RECIPIENT_SHOWN, recipientText, type RecipientKind } from "../../_lib/slack-recipient";
import { SLACK_POST_TO, type RecipientPick } from "../../_lib/step-forms";
import {
  LIST_BUSY,
  LIST_FAILURE,
  POST_TO_OPTION,
  enteredPick,
  pickedNote,
  postToOptions,
  type ListFailure,
  type PostToLists,
  type PostToOption,
} from "../../_lib/step-forms/slack-post-to";
import { READ } from "../../_lib/use-read";
import { useSlackList } from "../../_lib/use-slack-list";

/** The app's name as it's made (Slack's manifest, `/v1/slack/app`), read
 * once a page: it doesn't change. */
let botName: Promise<string | null> | null = null;

/** The name the app is made with, for `/invite @<it>`: a workspace that
 * renamed its app calls it otherwise. Null until read, or when it can't be. */
function useBotName(): string | null {
  const [bot, setBot] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    botName ??= (async () => {
      const res = await connectionActions.slackApp();
      if (redirectIfUnauthenticated(res)) return null;
      return res.status === RESULT.OK ? res.data.bot_name : null;
    })();
    void (async () => {
      const name = await botName;
      // Not read: the next field to open asks again.
      if (name === null) botName = null;
      if (live) setBot(name);
    })();
    return () => {
      live = false;
    };
  }, []);
  return bot;
}

/** One line under Post to about a list that couldn't be read. */
type Problem = { key: string; words: string; retry: (() => void) | null };

/** What's said of `kind`'s list that couldn't be read, or null (a gone
 * connection: its own field says so). */
function problemWords(kind: RecipientKind, failure: ListFailure): string | null {
  switch (failure.why) {
    case LIST_FAILURE.RECONNECT:
      return failure.message;
    case LIST_FAILURE.BUSY:
      return LIST_BUSY;
    case LIST_FAILURE.FAILED:
      return RECIPIENT_SHOWN[kind].unread;
    case LIST_FAILURE.GONE:
      return null;
    default:
      throw new Error(`No words for a list failure ${String((failure as { why: unknown }).why)}`);
  }
}

/** What's said of the lists that couldn't be read, once each: a connection
 * Slack won't take (its words, and a way to Settings), too many reads (wait,
 * Retry), a list that failed (Retry). A gone connection says nothing here:
 * its field does. */
function problemsOf(lists: PostToLists, retries: Record<RecipientKind, () => void>): Problem[] {
  const problems: Problem[] = [];
  for (const kind of RECIPIENT_KINDS) {
    const read = lists[kind];
    if (read.status !== READ.ERROR) continue;
    const words = problemWords(kind, read.failure);
    if (words === null) continue;
    const retry = read.failure.why === LIST_FAILURE.RECONNECT ? null : retries[kind];
    const same = problems.find((problem) => problem.words === words);
    if (!same) problems.push({ key: kind, words, retry });
    else if (same.retry && retry) {
      const first = same.retry;
      same.retry = () => {
        first();
        retry();
      };
    }
  }
  return problems;
}

/** Who a Slack step posts to: one search menu over the connection's
 * workspace, its channels then its people (`postToOptions`), so typing finds
 * either. A list Slack stopped short, or one that couldn't be read, ends its
 * group with a way to enter an id. Under the field: what there is to know
 * of the pick (`pickedNote`, with Check again, also asked when this tab is
 * shown again), and each list that couldn't be read (`problemsOf`). */
export function SlackRecipientField({
  id,
  connectionId,
  value,
  onChange,
  error,
}: {
  id: string;
  connectionId: string | null;
  value: RecipientPick | null;
  onChange: (pick: RecipientPick | null) => void;
  error?: string;
}) {
  const channels = useSlackList<SlackChannel>(RECIPIENT_KIND.CHANNEL, connectionId, connectionActions.slackChannels);
  const users = useSlackList<SlackUser>(RECIPIENT_KIND.USER, connectionId, connectionActions.slackUsers);
  const lists: PostToLists = { [RECIPIENT_KIND.CHANNEL]: channels.read, [RECIPIENT_KIND.USER]: users.read };
  const bot = useBotName();
  const [query, setQuery] = useState("");
  // The kind whose id is being typed (after "Enter an id"), or null.
  const [entering, setEntering] = useState<RecipientKind | null>(null);
  const typing = entering ?? (enteredPick(value, lists) && value ? value.kind : null);

  const note = pickedNote(value, lists, bot);
  const refreshPicked = value?.kind === RECIPIENT_KIND.CHANNEL ? channels.refresh : users.refresh;
  // Back from Slack (an invite, a channel made): read its list again.
  useEffect(() => {
    if (!note) return;
    const shown = () => {
      if (document.visibilityState === "visible") refreshPicked();
    };
    document.addEventListener("visibilitychange", shown);
    return () => document.removeEventListener("visibilitychange", shown);
  }, [note, refreshPicked]);

  const options = connectionId ? postToOptions(lists, query) : [];
  const picked = (option: PostToOption) =>
    option.pick !== null && value?.kind === option.pick.kind && value.id === option.pick.id;
  const choices: SearchMenuChoice<PostToOption>[] = options.map((option) => ({
    key: option.key,
    value: option,
    group: option.group,
    groupContent: <Highlight text={option.group} query={query} />,
    disabled: option.role === POST_TO_OPTION.MORE,
    content: (
      <span className="flex items-baseline justify-between gap-3">
        <span className={cn("min-w-0 truncate", picked(option) && "font-medium", !option.pick && "text-muted")}>
          {option.pick ? <Highlight text={option.label} query={query} /> : option.label}
        </span>
        <span className="flex shrink-0 items-center gap-2">
          {option.aside && (
            <span className="text-[13px] text-muted">
              <Highlight text={option.aside} query={query} />
            </span>
          )}
          {picked(option) && <CheckIcon aria-hidden className="size-4 self-center text-signal" />}
        </span>
      </span>
    ),
  }));

  const loading = channels.read.status === READ.LOADING || users.read.status === READ.LOADING;
  const noMatch = !connectionId
    ? "Choose a connection first"
    : loading
      ? "Loading…"
      : query.trim()
        ? "Nothing matches"
        : "No channels or people to post to";
  const problems = problemsOf(lists, { [RECIPIENT_KIND.CHANNEL]: channels.retry, [RECIPIENT_KIND.USER]: users.retry });
  const enterId = `${id}-enter`;
  const described = error || note ? fieldMessageId(id) : undefined;

  return (
    <FormField
      label={SLACK_POST_TO}
      htmlFor={id}
      error={error}
      hint={
        note && (
          <>
            {note}{" "}
            <button type="button" className="text-accent hover:underline" onClick={refreshPicked}>
              Check again
            </button>
          </>
        )
      }
      keepHint
    >
      <SearchMenu<PostToOption>
        id={id}
        label={SLACK_POST_TO}
        invalid={Boolean(error)}
        describedBy={described}
        buttonClassName={fieldClasses(Boolean(error), "flex w-full items-center justify-between gap-2 text-left")}
        buttonContent={
          <>
            <span className={cn("truncate", !value && "text-muted")}>
              {value ? recipientText(value) : "Choose a channel or person"}
            </span>
            <ChevronDownIcon aria-hidden className="size-4 shrink-0 text-muted" />
          </>
        }
        placeholder="Search channels and people"
        query={query}
        onQueryChange={setQuery}
        choices={choices}
        onPick={(option) => {
          if (option.pick) {
            setEntering(null);
            return onChange(option.pick);
          }
          setEntering(option.kind);
          onChange(null);
        }}
        noMatch={noMatch}
      />
      {typing && (
        <div className="mt-2">
          <label htmlFor={enterId} className="sr-only">
            The {RECIPIENT_SHOWN[typing].one}&apos;s id
          </label>
          <Input
            id={enterId}
            autoFocus={entering !== null}
            placeholder={RECIPIENT_SHOWN[typing].idFormat}
            value={value?.kind === typing ? value.id : ""}
            invalid={Boolean(error)}
            aria-describedby={described}
            className="font-mono"
            onChange={(event) => {
              const typed = event.target.value.trim();
              onChange(typed ? { kind: typing, id: typed, name: "" } : null);
            }}
          />
        </div>
      )}
      {problems.map((problem) =>
        problem.retry ? (
          <ReadFailed key={problem.key} words={problem.words} onRetry={problem.retry} className="mt-2" />
        ) : (
          <p key={problem.key} role="alert" className="mt-2 text-sm text-danger">
            {problem.words}{" "}
            {connectionId && (
              <OutboundLink href={RESOURCE_KINDS.slack_connection.routes.edit(connectionId)} className="text-accent">
                Edit in Settings
              </OutboundLink>
            )}
          </p>
        ),
      )}
    </FormField>
  );
}
