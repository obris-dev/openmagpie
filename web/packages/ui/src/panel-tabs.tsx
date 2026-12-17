"use client";

import { useId, useRef, type KeyboardEvent, type ReactNode } from "react";

import { cn } from "./cn";
import { CompactCount } from "./compact-count";
import { tabClasses } from "./tab-classes";

/** One tab of `PanelTabs`: its label, a count beside it, and its panel. */
export type PanelTab = { key: string; label: string; count?: number; panel: ReactNode };

/** Tabs that switch panels in place, inside one surface (a drawer's
 * Settings | Used by), drawn and reached like a page's tabs (the app's route
 * `Tabs`): every tab is in the Tab order, as a page's tab links are, and the
 * arrow keys also move between them; the open one is underlined in the
 * accent, a count beside a label. Every panel stays mounted while hidden,
 * so a form keeps what was typed in it across a switch. `disabled` holds the
 * open tab while something it started is pending (a drawer's Save), so its
 * answer lands where it can be seen. `label` names the bar for a screen
 * reader. */
export function PanelTabs({
  tabs,
  selected,
  onChange,
  label,
  disabled = false,
  className,
}: {
  tabs: PanelTab[];
  /** The open tab's `key`. */
  selected: string;
  onChange: (key: string) => void;
  label: string;
  disabled?: boolean;
  className?: string;
}) {
  const id = useId();
  const buttons = useRef<(HTMLButtonElement | null)[]>([]);
  const tabId = (key: string) => `${id}-tab-${key}`;
  const panelId = (key: string) => `${id}-panel-${key}`;

  // Left / Right (and Home / End) move to a tab and open it.
  function keyDown(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    const last = tabs.length - 1;
    const to = {
      ArrowRight: index === last ? 0 : index + 1,
      ArrowLeft: index === 0 ? last : index - 1,
      Home: 0,
      End: last,
    }[event.key];
    if (to === undefined || disabled) return;
    event.preventDefault();
    onChange(tabs[to]!.key);
    buttons.current[to]?.focus();
  }

  return (
    <div className={className}>
      {/* Each tab pads its words so the focus ring has room round them; the
          gap shrinks to match (the words stay 24px apart) and the first tab
          pulls left, so its words line up with the panel's. */}
      <div role="tablist" aria-label={label} className="mb-4 flex gap-x-3 border-b border-hairline">
        {tabs.map((tab, index) => {
          const open = tab.key === selected;
          return (
            <button
              key={tab.key}
              ref={(button) => {
                buttons.current[index] = button;
              }}
              type="button"
              role="tab"
              id={tabId(tab.key)}
              aria-selected={open}
              aria-controls={panelId(tab.key)}
              disabled={disabled && !open}
              onClick={() => onChange(tab.key)}
              onKeyDown={(event) => keyDown(event, index)}
              className={cn(
                tabClasses(open),
                "-mb-px px-1.5 first:-ml-1.5",
                "disabled:cursor-not-allowed disabled:opacity-60 disabled:hover:text-muted",
              )}
            >
              {tab.label}
              {tab.count !== undefined && <CompactCount n={tab.count} className="tabular-nums text-muted" />}
            </button>
          );
        })}
      </div>
      {tabs.map((tab) => (
        <div key={tab.key} role="tabpanel" id={panelId(tab.key)} aria-labelledby={tabId(tab.key)} hidden={tab.key !== selected}>
          {tab.panel}
        </div>
      ))}
    </div>
  );
}
