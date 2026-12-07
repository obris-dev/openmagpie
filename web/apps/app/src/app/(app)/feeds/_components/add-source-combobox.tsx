"use client";

import { useState } from "react";
import { PlusIcon } from "@heroicons/react/20/solid";
import { Combobox, type ComboboxChoice } from "@magpie/ui";

import { SECTIONS, suggestionsFor, type Section, type Suggestion } from "../_lib/source-sections";
import type { SectionStatus } from "../_lib/use-source-kinds";

/** What picking a choice does: add one source where it belongs, or open a
 * section for a kind. */
type Pick = { type: "add"; suggestion: Suggestion } | { type: "kind"; section: Section };

/** "Add a source…": opened, its list is the kinds not on the page yet (the
 * catalog, each with what to type, and "Needs setup" where the server lacks
 * it); typed text that reads as a source offers to add it to its kind, and a
 * plain word offers each kind it could be. */
export function AddSourceCombobox({
  statuses,
  shown,
  onAdd,
  onOpenSection,
}: {
  statuses: SectionStatus[];
  shown: Section[];
  onAdd: (suggestion: Suggestion) => void;
  onOpenSection: (section: Section) => void;
}) {
  const [query, setQuery] = useState("");
  const setupOf = new Map(statuses.map(({ section, setup }) => [section, setup]));
  const typed = query.trim();

  const adds: ComboboxChoice<Pick>[] = suggestionsFor(typed)
    .filter((suggestion) => setupOf.get(suggestion.section) === "")
    .map((suggestion) => ({
      key: `add:${suggestion.section}:${suggestion.label}`,
      value: { type: "add", suggestion },
      content: (
        <>
          <span className="font-medium">{suggestion.label}</span>{" "}
          <span className="text-muted">to {SECTIONS[suggestion.section].label}</span>
        </>
      ),
    }));
  const kinds: ComboboxChoice<Pick>[] = statuses
    .filter(({ section }) => !shown.includes(section))
    .filter(({ section }) => !typed || SECTIONS[section].label.toLowerCase().includes(typed.toLowerCase()))
    .map(({ section, setup }) => ({
      key: `kind:${section}`,
      value: { type: "kind", section },
      content: (
        <>
          <span className="flex items-center gap-2 font-medium">
            {SECTIONS[section].label}
            {setup && <span className="text-xs text-warning">Needs setup</span>}
          </span>
          <span className="block text-muted">{SECTIONS[section].about ?? SECTIONS[section].box?.hint}</span>
        </>
      ),
    }));

  return (
    <Combobox<Pick>
      aria-label="Add a source"
      placeholder="Add a source…"
      icon={<PlusIcon className="size-4" />}
      className="max-w-lg"
      query={query}
      onQueryChange={setQuery}
      choices={[...adds, ...kinds]}
      onPick={(chosen) => {
        if (chosen.type === "add") onAdd(chosen.suggestion);
        else onOpenSection(chosen.section);
        setQuery("");
      }}
    />
  );
}
