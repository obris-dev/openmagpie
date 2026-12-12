"use client";

import { useEffect, useState } from "react";
import { RESULT, engineActions } from "@magpie/api-utils";
import { AdvancedSettings, Checkbox, FormField, Input, Select, Textarea } from "@magpie/ui";

import { FILTER_FIELD, FILTER_FORM, type FilterValues } from "../../_lib/step-forms";
import { modelOptions, type EngineRead } from "../../_lib/step-forms/model-options";
import type { FieldsProps } from "./view";

/** A filter's fields: what it looks for, the score a post passes at and the
 * model; whether it reads linked pages, on by default, under Advanced. */
export function FilterFields({ values, onChange, errors, idPrefix }: FieldsProps<FilterValues>) {
  const [engines, setEngines] = useState<EngineRead>({ status: "loading" });

  useEffect(() => {
    let cancelled = false;
    async function load() {
      const res = await engineActions.list();
      if (cancelled) return;
      setEngines(
        res.status === RESULT.OK
          ? { status: "ok", engines: res.data.items ?? [], defaultKind: res.data.default_kind ?? "" }
          : { status: "error" },
      );
    }
    void load();
    return () => {
      cancelled = true;
    };
  }, []);

  const id = (field: string) => `${idPrefix}-${field}`;
  const model = modelOptions(engines, values.model);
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
        hint="Above 0, up to 1; higher lets fewer posts through"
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
      <FormField
        label="Model"
        htmlFor={id(FILTER_FIELD.ENGINE)}
        hint={model.note ?? undefined}
        error={errors[FILTER_FIELD.ENGINE]}
      >
        <Select
          id={id(FILTER_FIELD.ENGINE)}
          label="Model"
          // A step saved naming the default engine shows as its engine-less
          // option; its saved value changes only when another is picked.
          value={model.selected}
          onChange={(picked) => onChange({ ...values, model: picked })}
          options={model.options}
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
            {/* A block on its own 20px line: inline, it sat on the 24px line
                of the text around it, 3px below the box's middle. */}
            <label htmlFor={id(FILTER_FIELD.READ_LINKED)} className="block text-sm font-medium text-foreground">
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
