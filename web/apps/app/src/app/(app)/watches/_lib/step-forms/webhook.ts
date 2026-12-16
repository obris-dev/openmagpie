import { WebhookMethodSchema, type WebhookConfig, type WebhookMethod } from "@magpie/schema";

import {
  DELIVERY_FIELD,
  checkDelivery,
  deliveryConfig,
  deliveryOf,
  startDelivery,
  unreadableDelivery,
  type DeliveryValues,
} from "./delivery";
import { nextRowKey, type NamedRow } from "./keys";
import { MASKED } from "./masked";
import { newCheck, type CheckInto, type StepConfig, type StepForm } from "./view";

/** A webhook step's settings as the form sends them, keyed as the contract
 * names them: what it sends and when (`DELIVERY_FIELD`), and where. The
 * Secret is the Authorization header (a token on its own sent as Bearer, a
 * value naming its scheme as typed), so its messages live under
 * `headers.Authorization`; a header row's under `headers[i].name` /
 * `headers[i].value` (the form's check) or `headers.<name>` (the server's). */
export const WEBHOOK_FIELD = { ...DELIVERY_FIELD, URL: "url", METHOD: "method", HEADERS: "headers" } as const;

/** The header the Secret is sent as, and how a token on its own is sent in
 * it. A value that names its own scheme (`Basic …`, `token …`, `Bearer …`)
 * is sent as typed. */
export const SECRET_HEADER = "Authorization";
const BEARER = "Bearer ";
const HAS_SCHEME = /^\S+\s+\S/;

/** Where the Secret's messages sit. */
export const SECRET_PATH = `${WEBHOOK_FIELD.HEADERS}.${SECRET_HEADER}`;

/** The two boxes of a header row. */
export const HEADER_PART = { NAME: "name", VALUE: "value" } as const;
export type HeaderPart = (typeof HEADER_PART)[keyof typeof HEADER_PART];

/** A header name the server's HTTP client takes (an RFC 9110 token). */
const HEADER_NAME = /^[!#$%&'*+.^_`|~0-9A-Za-z-]+$/;

/** One header row: its name and value as typed (`MASKED` for a saved value
 * left as it was), and the name it was saved under (null for a new row).
 * `key` is the row's own (for React), never sent. */
export type HeaderRow = NamedRow & { key: string; value: string };

/** Where a webhook sends: its URL (a saved one comes back masked,
 * `https://host/***`, and is sent back as it is unless replaced), the
 * Secret (`MASKED` for a saved one kept, "" for none) and the name its
 * saved header has (the CLI may have saved `authorization`; a kept one goes
 * back under it, since the server keeps a value by its exact name), the
 * method and any other headers. */
export type WebhookTarget = {
  url: string;
  secret: string;
  secretName: string;
  method: WebhookMethod;
  headers: HeaderRow[];
};

/** A webhook step's form: what it sends and when, and where. */
export type WebhookValues = DeliveryValues & WebhookTarget;

/** A header row; `saved`, the name of the saved header it opens. */
export function headerRow(name = "", value = "", saved: string | null = null): HeaderRow {
  return { key: nextRowKey("header"), name, value, saved };
}

/** Where header row `index`'s name or value sits: `headers[1].name`. */
export function headerPath(index: number, part: HeaderPart): string {
  return `${WEBHOOK_FIELD.HEADERS}[${index}].${part}`;
}

const POST = WebhookMethodSchema.enum.POST;

/** A new target: nothing typed, POST. */
export function emptyTarget(): WebhookTarget {
  return { url: "", secret: "", secretName: SECRET_HEADER, method: POST, headers: [] };
}

/** Whether `name` is the Secret's header, in any case (header names are
 * case-insensitive; the CLI saves them as typed). */
function isSecretHeader(name: string): boolean {
  return name.trim().toLowerCase() === SECRET_HEADER.toLowerCase();
}

/** A saved target's values: its masked URL and headers, the Authorization
 * header (in any case) as the Secret, kept under its saved name. */
export function targetOf(config: StepConfig): WebhookTarget {
  const saved = config[WEBHOOK_FIELD.HEADERS];
  const headers = typeof saved === "object" && saved !== null && !Array.isArray(saved) ? saved : {};
  const entries = Object.entries(headers).filter((entry): entry is [string, string] => typeof entry[1] === "string");
  // The first Authorization (in any case) is the Secret; a second one the
  // CLI saved in another case stays a header row, so nothing is dropped.
  const secret = entries.find(([name]) => isSecretHeader(name));
  const method = WebhookMethodSchema.safeParse(config[WEBHOOK_FIELD.METHOD]);
  return {
    url: typeof config[WEBHOOK_FIELD.URL] === "string" ? (config[WEBHOOK_FIELD.URL] as string) : "",
    secret: secret?.[1] ?? "",
    secretName: secret?.[0] ?? SECRET_HEADER,
    method: method.success ? method.data : POST,
    headers: entries.filter((entry) => entry !== secret).map(([name, value]) => headerRow(name, value, name)),
  };
}

/** The Authorization value for a typed Secret: as typed when it names its
 * scheme (one space after it, as RFC 9110 has it), else a Bearer token. */
export function authorizationOf(secret: string): string {
  const typed = secret.trim();
  return HAS_SCHEME.test(typed) ? typed.replace(/^(\S+)\s+/, "$1 ") : `${BEARER}${typed}`;
}

/** A scheme typed with no token after it (`Bearer`), which would otherwise
 * be sent as a Bearer token named "Bearer". */
const SCHEME_ALONE = /^(bearer|basic|token)$/i;

/** Whether `path` is where the Secret's message sits, whatever case its
 * header was saved in (the server names an entry by its saved name). */
export function isSecretPath(path: string): boolean {
  return path.toLowerCase() === SECRET_PATH.toLowerCase();
}

/** The Secret's message, under any case of its header's name. */
export function secretError(errors: Partial<Record<string, string>>): string | undefined {
  return Object.entries(errors).find(([path]) => isSecretPath(path))?.[1];
}

/** Whether a message belongs under Advanced (the method, a header other than
 * the Secret), so it opens to show it. */
export function targetAdvancedError(errors: Partial<Record<string, string>>): boolean {
  return Object.keys(errors).some(
    (path) => path === WEBHOOK_FIELD.METHOD || (path.startsWith(WEBHOOK_FIELD.HEADERS) && !isSecretPath(path)),
  );
}

/** The target's settings: the URL as typed (or still masked), the method,
 * and the headers with the Secret as its Authorization header (masked under
 * its saved name when kept, `authorizationOf` when typed, left out when
 * cleared). */
export function targetConfig(target: WebhookTarget) {
  const headers = Object.fromEntries(
    target.headers.map((row) => [row.name.trim(), row.value === MASKED ? MASKED : row.value.trim()]),
  );
  const secret = target.secret.trim();
  if (secret === MASKED) headers[target.secretName] = MASKED;
  else if (secret) headers[SECRET_HEADER] = authorizationOf(secret);
  return {
    [WEBHOOK_FIELD.URL]: target.url.trim(),
    [WEBHOOK_FIELD.METHOD]: target.method,
    [WEBHOOK_FIELD.HEADERS]: headers,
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

/** The URL; the Secret (not a scheme on its own); and each header: a name
 * the server takes, no two the same (in any case), not the Secret's, and a
 * value (a saved one renamed needs its value typed again: the server keeps a
 * saved value by its name). A saved header left as it was isn't held to the
 * name rules: the CLI may have saved one the form wouldn't take, and an
 * untouched step must still save. */
export function checkTarget(target: WebhookTarget, { required, problems }: CheckInto): void {
  const url = target.url.trim();
  if (!url) required.push(WEBHOOK_FIELD.URL);
  // A saved URL the server couldn't read comes back as the bare sentinel.
  else if (url !== MASKED) {
    const problem = urlProblem(url);
    if (problem) problems[WEBHOOK_FIELD.URL] = problem;
  }
  const secret = target.secret.trim();
  if (SCHEME_ALONE.test(secret)) problems[SECRET_PATH] = `Add the token after ${secret}.`;
  const seen = new Set<string>();
  target.headers.forEach((row, index) => {
    const name = row.name.trim();
    const lower = name.toLowerCase();
    const namePath = headerPath(index, HEADER_PART.NAME);
    const valuePath = headerPath(index, HEADER_PART.VALUE);
    const keptAsSaved = row.saved !== null && name === row.saved;
    if (!name) required.push(namePath);
    else if (keptAsSaved) {
      // Left as it was: the server took it, so it's sent as it is.
    } else if (!HEADER_NAME.test(name)) problems[namePath] = "Use a name without spaces or marks like : / ( ).";
    else if (isSecretHeader(name)) problems[namePath] = "Put this in Secret.";
    else if (seen.has(lower)) problems[namePath] = `Another header is named ${name}.`;
    seen.add(lower);
    if (!row.value.trim()) required.push(valuePath);
    else if (row.value === MASKED && row.saved === null) problems[valuePath] = "Enter its real value.";
    else if (row.value === MASKED && name !== row.saved) problems[valuePath] = "Enter its value again.";
  });
}

/** What the list of what it sends is headed. */
export const WEBHOOK_LIST_HEADING = "What it sends";

/** What of a saved webhook step the form can't show: a method it doesn't
 * know, a header value that isn't text, and the delivery's (`unreadableDelivery`). */
export function unreadableWebhook(config: StepConfig): string[] {
  const unreadable = unreadableDelivery(config, WEBHOOK_FIELD.FIELDS, WEBHOOK_LIST_HEADING);
  const method = config[WEBHOOK_FIELD.METHOD];
  if (method !== undefined && !WebhookMethodSchema.safeParse(method).success) unreadable.push("Method");
  const headers = config[WEBHOOK_FIELD.HEADERS];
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

export const WEBHOOK_FORM: StepForm<WebhookValues, WebhookConfig> = {
  fields: Object.values(WEBHOOK_FIELD),
  maps: [WEBHOOK_FIELD.FIELDS, WEBHOOK_FIELD.HEADERS],
  fieldOf: {
    rows: WEBHOOK_FIELD.FIELDS,
    delivery: WEBHOOK_FIELD.DELIVERY,
    every: WEBHOOK_FIELD.EVERY,
    url: WEBHOOK_FIELD.URL,
    // Only the Secret's own message: other headers' stay as they were.
    secret: SECRET_PATH,
    secretName: SECRET_PATH,
    method: WEBHOOK_FIELD.METHOD,
    headers: WEBHOOK_FIELD.HEADERS,
  },
  empty: () => ({ ...startDelivery(), ...emptyTarget() }),
  fromConfig: (config) => ({ ...deliveryOf(config, WEBHOOK_FIELD.FIELDS), ...targetOf(config) }),
  toConfig: (values, prior: StepConfig = {}) => ({
    ...prior,
    ...deliveryConfig(values, WEBHOOK_FIELD.FIELDS),
    ...targetConfig(values),
  }),
  unreadable: unreadableWebhook,
  changed: targetChanged,
  check: (values) => {
    const check = newCheck();
    checkTarget(values, check);
    checkDelivery(values, WEBHOOK_FIELD.FIELDS, check);
    return check;
  },
};
