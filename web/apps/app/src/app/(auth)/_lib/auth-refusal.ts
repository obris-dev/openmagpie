import { ApiError, GENERIC_FAILURE, UNREACHABLE_FAILURE, fieldErrors, refusalOf } from "@magpie/api-utils";

import { REQUIRED } from "@/app/_lib/form-copy";
import { splitRefusalBy } from "@/app/_lib/form-check";

/** The fields a sign-in or sign-up form shows an error under. */
export const AUTH_FIELD = { EMAIL: "email", PASSWORD: "password" } as const;
export type AuthField = (typeof AUTH_FIELD)[keyof typeof AUTH_FIELD];
const SHOWN: readonly string[] = Object.values(AUTH_FIELD);

/** What a sign-in or sign-up form says is wrong, and where (DESIGN.md: errors
 * sit under the field they belong to): each field's message, and the box's
 * above the form (a reason no field shows, the server not answering). */
export type AuthRefusal = { fields: Partial<Record<AuthField, string>>; footer: string };

/** A refused sign-in or sign-up, split as every form splits a refusal
 * (`splitRefusalBy`), by the request funnel's rule (`refusalOf`: only a 400's
 * or 409's words are for the reader, the rest read as the general line): the
 * server's field errors under their fields (`{"password": ["This password is
 * too common."]}`, `{"email": ["An account with this email already exists.
 * Sign in instead."]}`), any other reason in the box. A request that never
 * got an answer says the server couldn't be reached. Sign-in's wrong
 * credentials (a 401) are the form's own words, said before this. */
export function authRefusal(err: unknown): AuthRefusal {
  if (!(err instanceof ApiError)) {
    // `fetch` rejects with a TypeError when there's no answer at all.
    return { fields: {}, footer: err instanceof TypeError ? UNREACHABLE_FAILURE : GENERIC_FAILURE };
  }
  const { message, body } = refusalOf(err.status, err.body);
  return splitRefusalBy(fieldErrors(body), message, (key) => SHOWN.includes(key));
}

/** The fields still empty, each "Required" under it (DESIGN.md: a required
 * field left empty says so when the button is pressed), checked before the
 * form is sent. */
export function missingFields(values: Record<AuthField, string>): AuthRefusal["fields"] {
  const missing: AuthRefusal["fields"] = {};
  if (!values.email.trim()) missing.email = REQUIRED;
  if (!values.password) missing.password = REQUIRED;
  return missing;
}
