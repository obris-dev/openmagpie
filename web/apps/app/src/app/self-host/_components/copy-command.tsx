"use client";

import { useEffect, useRef, useState } from "react";
import { ANALYTICS_EVENT, track } from "@magpie/ui/analytics";

const FEEDBACK_MS = 2_000;

const STATE = {
  IDLE: "idle",
  COPIED: "copied",
  // The browser refused clipboard access: the command is selected instead.
  SELECTED: "selected",
} as const;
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

/** The install command as the page's one dark element: the prompt is not
 * selectable, so copying by hand never picks up the `$`. Copying counts as
 * the page working (one analytics event). */
export function CopyCommand({ command }: { command: string }) {
  const [state, setState] = useState<State>(STATE.IDLE);
  const codeRef = useRef<HTMLElement>(null);

  useEffect(() => {
    if (state === STATE.IDLE) return;
    const timer = setTimeout(() => setState(STATE.IDLE), FEEDBACK_MS);
    return () => clearTimeout(timer);
  }, [state]);

  async function copy() {
    try {
      await navigator.clipboard.writeText(command);
      setState(STATE.COPIED);
      track(ANALYTICS_EVENT.INSTALL_COMMAND_COPIED);
    } catch {
      // No clipboard access (an insecure context, a denied permission):
      // select the text so the keyboard shortcut copies it.
      const code = codeRef.current;
      const selection = window.getSelection();
      if (code && selection) selection.selectAllChildren(code);
      setState(STATE.SELECTED);
    }
  }

  return (
    <div className="flex items-center gap-3 rounded-lg bg-ink-soft py-3 pr-3 pl-4 ring-1 ring-paper/10">
      <pre className="min-w-0 flex-1 overflow-x-auto font-mono text-sm text-paper">
        <span aria-hidden className="select-none text-signal">$ </span>
        <code ref={codeRef}>{command}</code>
      </pre>
      <button
        type="button"
        onClick={() => void copy()}
        className="shrink-0 rounded-md px-3 py-1.5 text-sm font-medium text-paper/80 ring-1 ring-paper/20 hover:bg-paper/10 hover:text-paper focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-signal"
      >
        {LABEL[state]}
      </button>
      <span aria-live="polite" className="sr-only">
        {ANNOUNCEMENT[state]}
      </span>
    </div>
  );
}
