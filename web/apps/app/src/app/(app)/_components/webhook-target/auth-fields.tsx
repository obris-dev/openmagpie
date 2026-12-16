"use client";

import { FormField, Input, Select, fieldMessageId } from "@magpie/ui";

import { MASKED } from "@/app/_lib/masked";
import {
  AUTH_HEADING,
  AUTH_KIND,
  AUTH_LABEL,
  AUTH_PATH,
  AUTHORIZATION,
  TARGET_FIELD,
  type AuthKind,
  type AuthValues,
} from "@/app/_lib/webhook-target";
import { SavedOr } from "../saved-or";

const KIND_OPTIONS: { value: AuthKind; label: string }[] = Object.values(AUTH_KIND).map((value) => ({
  value,
  label: AUTH_LABEL[value],
}));

/** How a webhook signs in to its receiver (DESIGN.md, the Webhook
 * paragraph under "A list inside a step"): the kind picked, then only that
 * kind's boxes, indented under it. Each secret (the
 * token, the password, the key) saved comes back as "Saved" with Replace;
 * the server builds the header from them. */
export function AuthFields({
  values,
  onChange,
  errors,
  idPrefix,
}: {
  values: AuthValues;
  onChange: (values: AuthValues) => void;
  errors: Partial<Record<string, string>>;
  idPrefix: string;
}) {
  const id = (field: string) => `${idPrefix}-${field}`;
  // The saved secret is masked in its kind's box (`saved`, the saved kind).
  const savedIn = (kind: AuthKind) => (values.saved === kind ? MASKED : null);
  const set = (part: Partial<AuthValues>) => onChange({ ...values, ...part });
  // A box's message (its error, else its hint) is read with it.
  const describedBy = (path: string, hint?: string) => (errors[path] || hint ? fieldMessageId(id(path)) : undefined);
  const secret = (path: string, label: string, field: "token" | "password" | "key", kind: AuthKind, hint?: string) => (
    <FormField label={label} htmlFor={id(path)} hint={hint} error={errors[path]}>
      <SavedOr
        id={id(path)}
        label={label}
        saved={savedIn(kind)}
        shown="Saved"
        value={values[field]}
        type="password"
        invalid={Boolean(errors[path])}
        describedBy={describedBy(path, hint)}
        onChange={(value) => set({ [field]: value })}
      />
    </FormField>
  );
  const plain = (path: string, label: string, field: "username" | "header", mono = false) => (
    <FormField label={label} htmlFor={id(path)} error={errors[path]}>
      <Input
        id={id(path)}
        value={values[field]}
        invalid={Boolean(errors[path])}
        aria-describedby={describedBy(path)}
        // Beside a password box a username reads as a login: kept from the
        // person's own, and offered to be saved as one (as `SavedOr`).
        autoComplete="off"
        data-1p-ignore
        data-lpignore="true"
        data-bwignore
        data-form-type="other"
        spellCheck={false}
        className={mono ? "font-mono" : undefined}
        onChange={(event) => set({ [field]: event.target.value })}
      />
    </FormField>
  );
  return (
    <div className="space-y-3">
      <FormField label={AUTH_HEADING} htmlFor={id(TARGET_FIELD.AUTH)} error={errors[TARGET_FIELD.AUTH]}>
        <Select
          id={id(TARGET_FIELD.AUTH)}
          label={AUTH_HEADING}
          value={values.kind}
          onChange={(kind) => set({ kind })}
          options={KIND_OPTIONS}
        />
      </FormField>
      {values.kind !== AUTH_KIND.NONE && (
        <div className="border-l-2 border-hairline pl-3">
          {values.kind === AUTH_KIND.BEARER &&
            secret(AUTH_PATH.TOKEN, "Token", "token", AUTH_KIND.BEARER, `Sent as ${AUTHORIZATION}: Bearer …`)}
          {values.kind === AUTH_KIND.BASIC && (
            <div className="grid gap-3 sm:grid-cols-2">
              {plain(AUTH_PATH.USERNAME, "Username", "username")}
              {secret(AUTH_PATH.PASSWORD, "Password", "password", AUTH_KIND.BASIC)}
            </div>
          )}
          {values.kind === AUTH_KIND.API_KEY && (
            <div className="grid gap-3 sm:grid-cols-[minmax(0,11rem)_minmax(0,1fr)]">
              {plain(AUTH_PATH.HEADER, "Header name", "header", true)}
              {secret(AUTH_PATH.KEY, "Key", "key", AUTH_KIND.API_KEY)}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
