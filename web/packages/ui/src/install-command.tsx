"use client";

import { useEffect, useRef, useState } from "react";
import { CheckIcon, ClipboardDocumentIcon } from "@heroicons/react/24/outline";
import {
  ANALYTICS_EVENT,
  track,
  type InstallCommandPlacement,
} from "./analytics-events";
import { COPY_OUTCOME, copyOrSelect } from "./copy-or-select";

const FEEDBACK_MS = 2_000;

const STATE = { IDLE: "idle", ...COPY_OUTCOME } as const;
type State = (typeof STATE)[keyof typeof STATE];

const LABEL: Record<State, string> = {
  [STATE.IDLE]: "Copy command",
  [STATE.COPIED]: "Copied",
  [STATE.SELECTED]: "Selected, copy it",
};

const ANNOUNCEMENT: Record<State, string> = {
  [STATE.IDLE]: "",
  [STATE.COPIED]: "Install command copied",
  [STATE.SELECTED]: "Install command selected; copy it with your keyboard",
};

/** The install command in a block that follows the theme: the prompt is not
 * selectable, so copying by hand never picks up the `$`. Each copy sends one
 * analytics event with its placement. The copy control is an icon (its label
 * is for screen readers and the tooltip), and on a narrow screen the command
 * wraps, so the whole command stays visible. */
export function InstallCommand({
  command,
  placement,
}: {
  command: string;
  placement: InstallCommandPlacement;
}) {
  const [state, setState] = useState<State>(STATE.IDLE);
  const codeRef = useRef<HTMLElement>(null);

  useEffect(() => {
    if (state === STATE.IDLE) return;
    const timer = setTimeout(() => setState(STATE.IDLE), FEEDBACK_MS);
    return () => clearTimeout(timer);
  }, [state]);

  async function copy() {
    const outcome = await copyOrSelect(
      () => navigator.clipboard.writeText(command),
      () => {
        const code = codeRef.current;
        const selection = window.getSelection();
        if (code && selection) selection.selectAllChildren(code);
      },
    );
    setState(outcome);
    if (outcome === COPY_OUTCOME.COPIED) {
      track(ANALYTICS_EVENT.INSTALL_COMMAND_COPIED, { placement });
    }
  }

  return (
    <div className="flex items-center gap-3 rounded-lg bg-surface py-3 pr-3 pl-4 ring-1 ring-hairline">
      <pre className="min-w-0 flex-1 overflow-x-auto py-1 font-mono whitespace-pre-wrap sm:whitespace-pre text-sm text-foreground">
        <span aria-hidden className="select-none text-signal">$ </span>
        <code ref={codeRef}>{command}</code>
      </pre>
      <button
        type="button"
        onClick={() => void copy()}
        aria-label={LABEL[state]}
        title={LABEL[state]}
        className="grid size-10 shrink-0 place-items-center rounded-md text-muted ring-1 ring-edge hover:bg-wash hover:text-foreground sm:size-8"
      >
        {state === STATE.COPIED ? (
          <CheckIcon aria-hidden className="size-4" />
        ) : (
          <ClipboardDocumentIcon aria-hidden className="size-4" />
        )}
      </button>
      <span aria-live="polite" className="sr-only">
        {ANNOUNCEMENT[state]}
      </span>
    </div>
  );
}
