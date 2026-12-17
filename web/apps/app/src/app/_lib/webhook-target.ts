import {
  ApiKeyAuthSchema,
  BasicAuthSchema,
  BearerAuthSchema,
  WebhookMethodSchema,
  type WebhookConfig,
  type WebhookMethod,
} from "@magpie/schema";

import type { CheckInto } from "./form-check";
import { MASKED, isMaskedUrl } from "./masked";
import { nextRowKey } from "./row-key";

/** Where a webhook sends and how it signs in, as a form holds it: the URL,
 * the auth, the method and the headers, with their checks and the settings
 * they're saved as: a webhook step's target and a saved webhook's (the
 * server's `WebhookTarget`), outside the watch pages so both forms use it. */

/** The target's settings, keyed as the contract names them. `auth` is how it
 * signs in to the receiver, the header the server builds from it. A header
 * row's messages live under `headers[i].name` / `headers[i].value` (the
 * form's check) or `headers.<name>` (the server's). */
export const TARGET_FIELD = {
  URL: "url",
  METHOD: "method",
  HEADERS: "headers",
  AUTH: "auth",
} as const;

/** The kinds of auth, as the contract names them, and none. */
export const AUTH_KIND = {
  NONE: "none",
  BEARER: BearerAuthSchema.shape.kind.value,
  BASIC: BasicAuthSchema.shape.kind.value,
  API_KEY: ApiKeyAuthSchema.shape.kind.value,
} as const;
export type AuthKind = (typeof AUTH_KIND)[keyof typeof AUTH_KIND];

/** How a webhook signs in, as the app names each kind (Postman's words);
 * typed over the contract's kinds, so a new one fails the type check here. */
export const AUTH_LABEL: Record<AuthKind, string> = {
  [AUTH_KIND.NONE]: "No auth",
  [AUTH_KIND.BEARER]: "Bearer token",
  [AUTH_KIND.BASIC]: "Basic auth",
  [AUTH_KIND.API_KEY]: "API key",
};

/** What the auth setting is headed, in the form, the step's Details, and
 * when a saved one can't be shown. */
export const AUTH_HEADING = "Authentication";

/** The header Bearer and Basic are sent as. */
export const AUTHORIZATION = "Authorization";

/** Where each auth box's messages sit: the server's path for it, the kind
 * then the field (`auth.bearer.token`), which the form's check uses too. */
export const AUTH_PATH = {
  TOKEN: `${TARGET_FIELD.AUTH}.${AUTH_KIND.BEARER}.token`,
  USERNAME: `${TARGET_FIELD.AUTH}.${AUTH_KIND.BASIC}.username`,
  PASSWORD: `${TARGET_FIELD.AUTH}.${AUTH_KIND.BASIC}.password`,
  HEADER: `${TARGET_FIELD.AUTH}.${AUTH_KIND.API_KEY}.header`,
  KEY: `${TARGET_FIELD.AUTH}.${AUTH_KIND.API_KEY}.key`,
} as const;

/** The auth as typed: its kind, and every kind's boxes, so switching kinds
 * and back keeps what was typed. A saved secret is `MASKED` in its kind's
 * box until replaced; `saved` is that kind (null for a new target or none
 * saved), the only box `MASKED` can stand in. */
export type AuthValues = {
  kind: AuthKind;
  saved: AuthKind | null;
  token: string;
  username: string;
  password: string;
  header: string;
  key: string;
};

/** The two boxes of a header row. */
export const HEADER_PART = { NAME: "name", VALUE: "value" } as const;
export type HeaderPart = (typeof HEADER_PART)[keyof typeof HEADER_PART];

/** A header name the server's HTTP client takes (an RFC 9110 token). */
const HEADER_NAME = /^[!#$%&'*+.^_`|~0-9A-Za-z-]+$/;

/** One header row: its name and value as typed (`MASKED` for a saved value
 * left as it was), and the name it was saved under (null for a new row).
 * `key` is the row's own (for React), never sent. */
export type HeaderRow = { key: string; name: string; value: string; saved: string | null };

/** Where a webhook sends: its URL (a saved one comes back masked,
 * `https://host/***`, and is sent back as it is unless replaced), its auth,
 * the method and any headers. `savedHost` is where a saved target sends
 * (its masked URL's scheme, host and port), so a secret left as saved is checked against a
 * new URL's; null for a new one. */
export type WebhookTarget = {
  url: string;
  auth: AuthValues;
  method: WebhookMethod;
  headers: HeaderRow[];
  savedHost: string | null;
};

/** A header row; `saved`, the name of the saved header it opens. */
export function headerRow(name = "", value = "", saved: string | null = null): HeaderRow {
  return { key: nextRowKey("header"), name, value, saved };
}

/** Where header row `index`'s name or value sits: `headers[1].name`. */
export function headerPath(index: number, part: HeaderPart): string {
  return `${TARGET_FIELD.HEADERS}[${index}].${part}`;
}

const POST = WebhookMethodSchema.enum.POST;

/** No auth, nothing typed. */
export function emptyAuth(): AuthValues {
  return { kind: AUTH_KIND.NONE, saved: null, token: "", username: "", password: "", header: "", key: "" };
}

/** A new target: nothing typed, POST, no auth. */
export function emptyTarget(): WebhookTarget {
  return { url: "", auth: emptyAuth(), method: POST, headers: [], savedHost: null };
}

const SAVED_AUTH = [BearerAuthSchema, BasicAuthSchema, ApiKeyAuthSchema] as const;

/** A saved auth's values (its secret as it came back, masked), or none. */
function authOf(saved: unknown): AuthValues {
  const auth = emptyAuth();
  for (const schema of SAVED_AUTH) {
    const read = schema.safeParse(saved);
    if (read.success) return { ...auth, ...read.data, saved: read.data.kind };
  }
  return auth;
}

/** The header `auth` is sent as, or null for none. */
export function authHeader(auth: AuthValues): string | null {
  if (auth.kind === AUTH_KIND.NONE) return null;
  return auth.kind === AUTH_KIND.API_KEY ? auth.header.trim() : AUTHORIZATION;
}

/** The auth's setting: null for none, else its kind's values, a secret
 * still masked sent back as it is (the server keeps the saved one). */
function authConfig(auth: AuthValues): WebhookConfig["auth"] {
  // A token or key is trimmed (pasted with a space or a line end); a
  // password's spaces are its own, so it's sent as typed.
  const secret = (value: string) => (value.trim() === MASKED ? MASKED : value.trim());
  switch (auth.kind) {
    case AUTH_KIND.NONE:
      return null;
    case AUTH_KIND.BEARER:
      return { kind: auth.kind, token: secret(auth.token) };
    case AUTH_KIND.BASIC:
      return {
        kind: auth.kind,
        username: auth.username.trim(),
        password: auth.password.trim() === MASKED ? MASKED : auth.password,
      };
    case AUTH_KIND.API_KEY:
      return { kind: auth.kind, header: auth.header.trim(), key: secret(auth.key) };
  }
}

/** Where `url` sends, for showing (a list's "Sends to"): its host and port,
 * or the URL as it came when it can't be read. */
export function shownHost(url: string): string {
  try {
    return new URL(url).host || url;
  } catch {
    return url;
  }
}

/** Where `url` sends (its scheme, host and port: the same host over plain
 * http is somewhere else), or null for one that can't be read. */
function hostOf(url: string): string | null {
  try {
    const origin = new URL(url).origin;
    return origin === "null" ? null : origin;
  } catch {
    return null;
  }
}

/** A saved target's values: its masked URL, auth secret and headers. */
export function targetOf(config: Record<string, unknown>): WebhookTarget {
  const saved = config[TARGET_FIELD.HEADERS];
  const headers = typeof saved === "object" && saved !== null && !Array.isArray(saved) ? saved : {};
  const entries = Object.entries(headers).filter((entry): entry is [string, string] => typeof entry[1] === "string");
  const method = WebhookMethodSchema.safeParse(config[TARGET_FIELD.METHOD]);
  return {
    url: typeof config[TARGET_FIELD.URL] === "string" ? (config[TARGET_FIELD.URL] as string) : "",
    auth: authOf(config[TARGET_FIELD.AUTH]),
    savedHost: hostOf(typeof config[TARGET_FIELD.URL] === "string" ? (config[TARGET_FIELD.URL] as string) : ""),
    method: method.success ? method.data : POST,
    headers: entries.map(([name, value]) => headerRow(name, value, name)),
  };
}

/** Whether a message belongs under Advanced (the method, a header), so it
 * opens to show it. */
export function targetAdvancedError(errors: Partial<Record<string, string>>): boolean {
  return Object.keys(errors).some((path) => path === TARGET_FIELD.METHOD || path.startsWith(TARGET_FIELD.HEADERS));
}

/** The target's settings: the URL as typed (or still masked), the method,
 * the headers, and the auth (null for none). */
export function targetConfig(target: WebhookTarget) {
  const headers = Object.fromEntries(
    target.headers.map((row) => [row.name.trim(), row.value === MASKED ? MASKED : row.value.trim()]),
  );
  return {
    [TARGET_FIELD.URL]: target.url.trim(),
    [TARGET_FIELD.METHOD]: target.method,
    [TARGET_FIELD.HEADERS]: headers,
    [TARGET_FIELD.AUTH]: authConfig(target.auth),
  };
}

/** A URL the server takes (its `check_delivery_url`): http or https, a host
 * right after the scheme, no space or backslash anywhere (Python reads
 * either into the host, a browser reads `\\` as `/`), and one a browser can
 * open. A masked saved one passes; the server checks the rest. */
function urlProblem(url: string): string | null {
  const unreadable = "Check the URL: it isn't one a browser can open.";
  const scheme = /^https?:\/\//i.exec(url);
  if (!scheme) return "Use a full URL, starting https://.";
  const rest = url.slice(scheme[0].length);
  if (rest.includes("://")) return "Use an http or https URL.";
  if (/[\s\\]/.test(url) || !/^[^/?#]/.test(rest)) return unreadable;
  try {
    new URL(url);
    return null;
  } catch {
    return unreadable;
  }
}

/** A secret the server can send in a header: one line. */
const CONTROL = /[\u0000-\u001f\u007f]/;

/** Text a header carries as it is: printable ASCII (the server's
 * `_header_safe`; Basic's value is encoded, so it takes any text). */
const HEADER_TEXT = /^[\u0020-\u007e]*$/;

/** Headers that shape the request itself, which an API key's can't be (the
 * server's `RESERVED_HEADERS`). */
const RESERVED_HEADERS = new Set(["host", "content-length", "content-type", "transfer-encoding", "connection", "keep-alive", "te", "trailer", "upgrade", "expect"]);

/** A token pasted with its scheme, which is added when it's sent. */
const BEARER_PREFIX = /^bearer(\s|$)/i;

/** A secret's name as its box is labelled, from its path (`auth.bearer.token`). */
function secretName(path: string): string {
  return path.slice(path.lastIndexOf(".") + 1);
}

/** The auth's boxes for its kind, as the server checks them
 * (`_webhook_auth.py`): each filled, a username without a colon (Basic joins
 * it to the password with one), a header name the server takes, a secret on
 * one line, a token or key in plain ASCII (sent in a header as it is), and a
 * token without Bearer (added when it's sent). */
function checkAuth(auth: AuthValues, moved: boolean, { required, problems }: CheckInto): void {
  const filled = (path: string, value: string, secret = false) => {
    const typed = value.trim();
    if (!typed) required.push(path);
    // The masked stand-in keeps a saved secret, so only in the saved kind's
    // box, and only while the URL stays on the host it was saved for.
    else if (secret && typed === MASKED && auth.saved !== auth.kind) problems[path] = "Use a value other than ***.";
    else if (secret && typed === MASKED && moved) problems[path] = `The URL changed where it sends: enter the ${secretName(path)} again.`;
    else if (typed !== MASKED && CONTROL.test(typed)) problems[path] = "Use one line, with no line breaks.";
    return typed !== MASKED && !problems[path] ? typed : null;
  };
  const headerText = (path: string, typed: string | null) => {
    if (typed !== null && !HEADER_TEXT.test(typed)) problems[path] = "Use plain letters, digits and symbols, no accents or emoji.";
  };
  if (auth.kind === AUTH_KIND.BEARER) {
    const token = filled(AUTH_PATH.TOKEN, auth.token, true);
    headerText(AUTH_PATH.TOKEN, token);
    if (token !== null && BEARER_PREFIX.test(token)) problems[AUTH_PATH.TOKEN] = 'Remove "Bearer" from the token.';
  }
  if (auth.kind === AUTH_KIND.BASIC) {
    filled(AUTH_PATH.USERNAME, auth.username);
    if (auth.username.includes(":")) problems[AUTH_PATH.USERNAME] = "Use a username without a colon.";
    filled(AUTH_PATH.PASSWORD, auth.password, true);
  }
  if (auth.kind === AUTH_KIND.API_KEY) {
    filled(AUTH_PATH.HEADER, auth.header);
    const header = auth.header.trim();
    if (header && !HEADER_NAME.test(header)) problems[AUTH_PATH.HEADER] = "Use a name without spaces or marks like : / ( ).";
    else if (RESERVED_HEADERS.has(header.toLowerCase())) problems[AUTH_PATH.HEADER] = `Use another header: ${header} can't be used.`;
    headerText(AUTH_PATH.KEY, filled(AUTH_PATH.KEY, auth.key, true));
  }
}

/** The URL; the auth (`checkAuth`); and each header: a name the server
 * takes, no two the same (in any case), not the one the auth sends, and a
 * value (a saved one renamed needs its value typed again: the server keeps
 * a saved value by its name). A saved header left as it was isn't held to
 * the name rules: the CLI may have saved one the form wouldn't take, and an
 * untouched step must still save. An Authorization header saved before
 * auth existed is still sent, until the auth sends that header. */
export function checkTarget(target: WebhookTarget, { required, problems }: CheckInto): void {
  const url = target.url.trim();
  if (!url) required.push(TARGET_FIELD.URL);
  // A saved URL the server couldn't read comes back as the bare sentinel.
  else if (url !== MASKED) {
    const problem = urlProblem(url);
    if (problem) problems[TARGET_FIELD.URL] = problem;
  }
  // A new URL on another host: a secret left as saved isn't sent there.
  const newHost = url && !isMaskedUrl(url) ? hostOf(url) : null;
  const moved = target.savedHost !== null && newHost !== null && newHost !== target.savedHost;
  checkAuth(target.auth, moved, { required, problems });
  const sentByAuth = authHeader(target.auth)?.toLowerCase();
  const seen = new Set<string>();
  target.headers.forEach((row, index) => {
    const name = row.name.trim();
    const lower = name.toLowerCase();
    const namePath = headerPath(index, HEADER_PART.NAME);
    const valuePath = headerPath(index, HEADER_PART.VALUE);
    const keptAsSaved = row.saved !== null && name === row.saved;
    if (!name) required.push(namePath);
    else if (sentByAuth && lower === sentByAuth) {
      problems[namePath] = "Remove this header, or set Authentication to No auth.";
    } else if (keptAsSaved) {
      // Left as it was: the server took it, so it's sent as it is.
    } else if (!HEADER_NAME.test(name)) problems[namePath] = "Use a name without spaces or marks like : / ( ).";
    else if (seen.has(lower)) problems[namePath] = `Another header is named ${name}.`;
    seen.add(lower);
    if (!row.value.trim()) required.push(valuePath);
    else if (row.value === MASKED && row.saved === null) problems[valuePath] = "Use a value other than ***.";
    else if (row.value === MASKED && name !== row.saved) problems[valuePath] = "Enter its value again.";
    else if (row.value === MASKED && moved) problems[valuePath] = "The URL changed where it sends: enter its value again.";
  });
}

/** What of a saved target a form can't show: a method it doesn't know, an
 * auth of a kind it doesn't know, a header value that isn't text. */
export function unreadableTarget(config: Record<string, unknown>): string[] {
  const unreadable: string[] = [];
  const method = config[TARGET_FIELD.METHOD];
  if (method !== undefined && !WebhookMethodSchema.safeParse(method).success) unreadable.push("Method");
  const auth = config[TARGET_FIELD.AUTH];
  if (auth !== undefined && auth !== null && !SAVED_AUTH.some((schema) => schema.safeParse(auth).success)) {
    unreadable.push(AUTH_HEADING);
  }
  const headers = config[TARGET_FIELD.HEADERS];
  const isMap = typeof headers === "object" && headers !== null && !Array.isArray(headers);
  if (headers !== undefined && (!isMap || Object.values(headers).some((value) => typeof value !== "string"))) {
    unreadable.push("Headers");
  }
  return unreadable;
}

/** Advanced's heading: a method off POST, and how many headers. */
export function targetChanged(target: WebhookTarget): string[] {
  const count = target.headers.length;
  return [
    ...(target.method === POST ? [] : [target.method]),
    ...(count ? [`${count} ${count === 1 ? "header" : "headers"}`] : []),
  ];
}
