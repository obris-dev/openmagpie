"use client";

import { useEffect, useState } from "react";
import { RESULT, engineActions } from "@magpie/api-utils";
import { FormField, Select } from "@magpie/ui";

import { modelOptions, type EngineRead } from "../../_lib/step-forms/model-options";

/** A step's Model: "Server default" (naming the default engine's model once
 * the server says it), then each reachable engine's models, read when the
 * drawer opens; a saved choice the server doesn't list stays as itself
 * (`modelOptions`). `value` is an `engineValue`. */
export function ModelField({
  id,
  value,
  error,
  onChange,
}: {
  id: string;
  value: string;
  error?: string;
  onChange: (value: string) => void;
}) {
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

  const model = modelOptions(engines, value);
  return (
    <FormField label="Model" htmlFor={id} hint={model.note ?? undefined} error={error}>
      <Select
        id={id}
        label="Model"
        // A step saved naming the default engine shows as its engine-less
        // option; its saved value changes only when another is picked.
        value={model.selected}
        onChange={onChange}
        options={model.options}
      />
    </FormField>
  );
}
