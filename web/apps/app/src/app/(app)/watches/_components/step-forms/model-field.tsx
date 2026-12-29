"use client";

import { useEffect, useState } from "react";
import { RESULT, engineActions } from "@magpie/api-utils";
import { FormField, Select } from "@magpie/ui";

import { ReadFailed } from "../../../_components/read-failed";
import { MODELS_UNREAD, modelOptions, type EngineRead } from "../../_lib/step-forms/model-options";

/** A step's Model: "Server default" (naming the model of the connection it
 * runs on once the server says it), then that connection's models, read when the
 * drawer opens; a saved choice the server doesn't list stays as itself
 * (`modelOptions`); a failed read says so under it, with Retry. `value` is
 * an `engineValue`. */
export function ModelField({
  id,
  value,
  connectionId,
  error,
  onChange,
}: {
  id: string;
  value: string;
  /** The LLM connection the step runs on; null for the account's default. */
  connectionId: string | null;
  error?: string;
  onChange: (value: string) => void;
}) {
  const [engines, setEngines] = useState<EngineRead>({ status: "loading" });
  // Bumped by Retry: the list read again.
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      const res = await engineActions.list();
      if (cancelled) return;
      setEngines(
        res.status === RESULT.OK
          ? {
              status: "ok",
              engines: res.data.items ?? [],
              defaultConnectionId: res.data.default_connection_id ?? null,
              defaultKind: res.data.default_kind ?? "",
            }
          : { status: "error" },
      );
    }
    void load();
    return () => {
      cancelled = true;
    };
  }, [attempt]);

  const model = modelOptions(engines, value, connectionId);
  return (
    <FormField label="Model" htmlFor={id} error={error}>
      <Select
        id={id}
        label="Model"
        // A step saved naming the default engine shows as its engine-less
        // option; its saved value changes only when another is picked.
        value={model.selected}
        onChange={onChange}
        options={model.options}
      />
      {engines.status === "error" && (
        <ReadFailed
          words={MODELS_UNREAD}
          onRetry={() => {
            setEngines({ status: "loading" });
            setAttempt((count) => count + 1);
          }}
          className="mt-2"
        />
      )}
    </FormField>
  );
}
