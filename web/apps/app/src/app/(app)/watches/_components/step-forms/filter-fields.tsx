"use client";

import { useEffect, useState } from "react";
import { RESULT, engineActions } from "@magpie/api-utils";
import type { EngineStatus } from "@magpie/schema";
import { AdvancedSettings, Checkbox, FormField, Input, Select, Textarea } from "@magpie/ui";

import { FILTER_FIELD, FILTER_FORM, engineOf, engineValue, type FilterValues } from "../../_lib/step-forms";
import type { FieldsProps } from "./view";

/** The model choices: the server's default, then each reachable engine's
 * models, and the step's own pin when the server doesn't list it now. */
function modelOptions(engines: EngineStatus[], current: string): { value: string; label: string }[] {
  const several = engines.length > 1;
  const listed = engines
    .filter((engine) => engine.available)
    .flatMap((engine) =>
      (engine.available_models ?? []).map((model) => ({
        value: engineValue(engine.kind, model),
        label: several ? `${model} (${engine.kind})` : model,
      })),
    );
  const options = [{ value: "", label: "Server default" }, ...listed];
  if (current && !options.some((option) => option.value === current)) {
    const pinned = engineOf(current);
    options.push({ value: current, label: `${pinned.model || `${pinned.kind} default`} (not available now)` });
  }
  return options;
}

/** A filter's fields: what it looks for, the score a post passes at and the
 * model; whether it reads linked pages, on by default, under Advanced. */
export function FilterFields({ values, onChange, errors, idPrefix }: FieldsProps<FilterValues>) {
  const [engines, setEngines] = useState<EngineStatus[]>([]);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      const res = await engineActions.list();
      if (!cancelled && res.status === RESULT.OK) setEngines(res.data.items ?? []);
    }
    void load();
    return () => {
      cancelled = true;
    };
  }, []);

  const id = (field: string) => `${idPrefix}-${field}`;
  return (
    <div className="space-y-6">
      <FormField label="Looks for" htmlFor={id(FILTER_FIELD.INSTRUCTIONS)} error={errors[FILTER_FIELD.INSTRUCTIONS]}>
        <Textarea
          id={id(FILTER_FIELD.INSTRUCTIONS)}
          rows={4}
          value={values.instructions}
          invalid={Boolean(errors[FILTER_FIELD.INSTRUCTIONS])}
          onChange={(event) => onChange({ ...values, instructions: event.target.value })}
        />
      </FormField>
      <FormField
        label="Passes at"
        htmlFor={id(FILTER_FIELD.THRESHOLD)}
        hint="0 to 1; higher lets fewer posts through"
        error={errors[FILTER_FIELD.THRESHOLD]}
      >
        <Input
          id={id(FILTER_FIELD.THRESHOLD)}
          type="number"
          inputMode="decimal"
          min={0}
          max={1}
          step={0.05}
          className="w-28"
          value={values.threshold}
          invalid={Boolean(errors[FILTER_FIELD.THRESHOLD])}
          onChange={(event) => onChange({ ...values, threshold: event.target.value })}
        />
      </FormField>
      <FormField label="Model" htmlFor={id(FILTER_FIELD.ENGINE)} error={errors[FILTER_FIELD.ENGINE]}>
        <Select
          id={id(FILTER_FIELD.ENGINE)}
          label="Model"
          value={values.model}
          onChange={(model) => onChange({ ...values, model })}
          options={modelOptions(engines, values.model)}
        />
      </FormField>
      <AdvancedSettings
        changed={FILTER_FORM.changed(values)}
        open={Boolean(errors[FILTER_FIELD.READ_LINKED])}
      >
        <div className="flex gap-3">
          <Checkbox
            id={id(FILTER_FIELD.READ_LINKED)}
            checked={values.readLinked}
            aria-describedby={`${id(FILTER_FIELD.READ_LINKED)}-hint`}
            className="relative top-0.5"
            onChange={(event) => onChange({ ...values, readLinked: event.target.checked })}
          />
          <div>
            <label htmlFor={id(FILTER_FIELD.READ_LINKED)} className="text-sm font-medium text-foreground">
              Read linked articles
            </label>
            <p id={`${id(FILTER_FIELD.READ_LINKED)}-hint`} className="text-sm text-muted">
              Score a post by the page it links to as well as its own text.
            </p>
          </div>
        </div>
      </AdvancedSettings>
    </div>
  );
}
