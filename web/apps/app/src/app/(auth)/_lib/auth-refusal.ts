import { ApiError, fieldErrors } from "@magpie/api-utils";

/** The fields a sign-in or sign-up form shows an error under. */
export type AuthField = "email" | "password";

/** What a refused sign-in or sign-up says, and where (DESIGN.md: errors sit
 * under the field they belong to): each field's message, and the one for the
 * box above the form (an email already taken, wrong credentials, or a reason
 * no field shows). */
export type AuthRefusal = { fields: Partial<Record<AuthField, string>>; form: string };

const AUTH_FIELDS: readonly AuthField[] = ["email", "password"];

/** Split what the server refused: its field errors (`{"password": ["This
 * password is too common."]}`) under their fields, any other message (its
 * `detail`, or a field the form doesn't show) in the box, and `fallback` when
 * nothing came back to say (no answer, or an error of our own). */
export function authRefusal(err: unknown, fallback: string): AuthRefusal {
  if (!(err instanceof ApiError)) return { fields: {}, form: fallback };
  const fields: AuthRefusal["fields"] = {};
  let unshown = "";
  for (const [key, message] of Object.entries(fieldErrors(err.body))) {
    if ((AUTH_FIELDS as readonly string[]).includes(key)) fields[key as AuthField] ??= message;
    else unshown ||= message;
  }
  const detail = detailOf(err.body);
  const form = detail || unshown || (Object.keys(fields).length > 0 ? "" : fallback);
  return { fields, form };
}

function detailOf(body: unknown): string {
  if (typeof body !== "object" || body === null || !("detail" in body)) return "";
  const { detail } = body as { detail: unknown };
  return typeof detail === "string" ? detail : "";
}
