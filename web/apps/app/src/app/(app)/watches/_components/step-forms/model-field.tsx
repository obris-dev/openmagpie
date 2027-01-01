"use client";

import { useEffect, useRef, useState } from "react";
import { RESULT, connectionActions, engineActions } from "@magpie/api-utils";
import { CheckIcon, ChevronDownIcon } from "@heroicons/react/16/solid";
import {
  FormField,
  Highlight,
  MetaLine,
  SearchMenu,
  cn,
  fieldClasses,
  fieldMessageId,
  type SearchMenuChoice,
} from "@magpie/ui";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { RESOURCE_KINDS } from "@/app/_lib/resource-kinds";
import { OutboundLink } from "../../../_components/outbound-link";
import { ReadFailed } from "../../../_components/read-failed";
import { choiceOf } from "../../_lib/step-forms/engine";
import {
  MODELS_UNREAD,
  modelOptions,
  pickedProblem,
  type EngineRead,
  type ModelChoice,
} from "../../_lib/step-forms/model-options";

/** A step's Model: a grouped search menu (`SearchMenu`) of Default, then
 * each LLM connection's models under its name (`modelOptions`), so picking a
 * model picks the connection it runs on. The label's line links to Settings;
 * under the field, only while the pick's connection hasn't been checked,
 * can't be reached or didn't list its model (`pickedProblem`), Check again
 * asks it now and reads the list again. The list is also read again when
 * another tab saves a connection, or this tab is shown again. */
export function ModelField({
  id,
  choice,
  error,
  onChange,
}: {
  id: string;
  choice: ModelChoice;
  error?: string;
  onChange: (choice: ModelChoice) => void;
}) {
  const [engines, setEngines] = useState<EngineRead>({ status: "loading" });
  const [checking, setChecking] = useState(false);
  const [query, setQuery] = useState("");

  // Reads the list again (Retry, Check again); the newest read wins.
  const reread = useRef<() => Promise<void>>(async () => {});

  useEffect(() => {
    let live = true;
    let latest = 0;
    async function read() {
      const mine = ++latest;
      const res = await engineActions.list();
      if (!live || mine !== latest || redirectIfUnauthenticated(res)) return;
      setEngines(
        res.status === RESULT.OK
          ? { status: "ok", engines: res.data.items ?? [], defaultConnectionId: res.data.default_connection_id ?? null }
          : { status: "error" },
      );
    }
    void read();
    reread.current = read;
    const stop = RESOURCE_KINDS.llm_connection.channel.on(() => void read());
    const shown = () => {
      if (document.visibilityState === "visible") void read();
    };
    document.addEventListener("visibilitychange", shown);
    return () => {
      live = false;
      stop();
      document.removeEventListener("visibilitychange", shown);
    };
  }, []);

  const runsOn = choice.connectionId ?? (engines.status === "ok" ? engines.defaultConnectionId : null);
  const none = engines.status === "ok" && engines.engines.length === 0;

  async function checkAgain() {
    if (!runsOn || checking) return;
    setChecking(true);
    const res = await connectionActions.checkNow(runsOn);
    if (redirectIfUnauthenticated(res)) return;
    await reread.current();
    setChecking(false);
  }

  const checkButton = (
    <button
      type="button"
      className="text-accent hover:underline disabled:text-muted"
      disabled={checking}
      onClick={() => void checkAgain()}
    >
      {checking ? "Checking…" : "Check again"}
    </button>
  );
  const links = [
    ...(runsOn && !none
      ? [
          {
            key: "edit",
            content: (
              <OutboundLink href={RESOURCE_KINDS.llm_connection.routes.edit(runsOn)} className="text-accent">
                Edit in Settings
              </OutboundLink>
            ),
          },
        ]
      : []),
    {
      key: "add",
      content: (
        <OutboundLink href={RESOURCE_KINDS.llm_connection.routes.make} className="text-accent">
          Add a connection
        </OutboundLink>
      ),
    },
  ];

  const model = modelOptions(engines, choice, query);
  const problem = pickedProblem(engines, choice);
  const hint = none ? (
    "No connections yet"
  ) : problem ? (
    <>
      {problem}
      {" | "}
      {checkButton}
    </>
  ) : undefined;
  const choices: SearchMenuChoice<string>[] = model.options.map((option) => ({
    key: option.value || "default",
    value: option.value,
    group: option.group,
    groupContent: option.group && (
      <span className="flex justify-between gap-3">
        <span className="truncate">
          <Highlight text={option.group} query={query} />
        </span>
        {option.status && <span className={cn("shrink-0", option.warning && "text-warning")}>{option.status}</span>}
      </span>
    ),
    disabled: option.disabled,
    content: (
      <span className="flex items-baseline justify-between gap-3">
        <span className={cn("min-w-0 truncate", option.value === model.selected && "font-medium")}>
          <Highlight text={option.label} query={query} />
        </span>
        <span className="flex shrink-0 items-center gap-2">
          {option.aside && <span className="font-mono text-[13px] text-muted">{option.aside}</span>}
          {option.value === model.selected && <CheckIcon aria-hidden className="size-4 self-center text-signal" />}
        </span>
      </span>
    ),
  }));
  return (
    <FormField label="Model" htmlFor={id} error={error} hint={hint} keepHint actions={<MetaLine items={links} />}>
      <SearchMenu<string>
        id={id}
        label="Model"
        invalid={Boolean(error)}
        describedBy={error || hint ? fieldMessageId(id) : undefined}
        buttonClassName={fieldClasses(Boolean(error), "flex w-full items-center justify-between gap-2 text-left")}
        buttonContent={
          <>
            <span className="truncate">{model.shown}</span>
            <ChevronDownIcon aria-hidden className="size-4 shrink-0 text-muted" />
          </>
        }
        placeholder="Search models"
        query={query}
        onQueryChange={setQuery}
        choices={choices}
        onPick={(value) => onChange(choiceOf(value))}
        noMatch="No models match"
      />
      {engines.status === "error" && (
        <ReadFailed
          words={MODELS_UNREAD}
          onRetry={() => {
            setEngines({ status: "loading" });
            void reread.current();
          }}
          className="mt-2"
        />
      )}
    </FormField>
  );
}
