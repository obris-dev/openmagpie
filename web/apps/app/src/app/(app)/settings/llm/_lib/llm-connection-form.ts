import {
  ConnectionInputSchema,
  ConnectionKindSchema,
  OpenAICompatSettingsSchema,
  ReasoningEffortSchema,
  type ConnectionStatusResponse,
  type ConnectionWire,
  type ReasoningEffort,
} from "@magpie/schema";
import type { ConnectionWrite } from "@magpie/api-utils";
import { STATUS_TONE, URL_SCHEME, splitUrl, urlPartsOf, type StatusTone } from "@magpie/ui";

import { newCheck, splitRefusalBy, type FormCheck } from "@/app/_lib/form-check";
import { MASKED } from "@/app/_lib/masked";
import { shownHost } from "@/app/_lib/webhook-target";

/** This page's kind of connection, as the contract names it. */
export const LLM_KIND = ConnectionKindSchema.enum.llm;

/** The one API an LLM connection speaks today (its settings' `api`). */
const OPENAI_COMPAT = OpenAICompatSettingsSchema.shape.api.unwrap().value;

/** An LLM connection's fields, by the names the server files a refusal under
 * (a 400's keys, a check's `field`). */
export const LLM_FIELD = {
  NAME: "name",
  ADDRESS: "base_url",
  KEY: "api_key",
  MODEL: "default_model",
  REASONING: "reasoning_effort",
  DEFAULT: "is_default",
} as const;

/** How long a name can be, from the contract. */
export const NAME_MAX = ConnectionInputSchema.shape.name.unwrap().options[0].maxLength ?? undefined;

/** Reasoning left unset: not sent, so the model thinks as it does by default. */
export const REASONING_UNSET = "";

/** Each reasoning level as its choice reads, held to the contract's levels. */
export const REASONING_LABEL: Record<ReasoningEffort, string> = {
  none: "None",
  minimal: "Minimal",
  low: "Low",
  medium: "Medium",
  high: "High",
  xhigh: "Extra high",
  max: "Max",
};

export type LlmFormValues = {
  name: string;
  address: string;
  apiKey: string;
  model: string;
  reasoning: ReasoningEffort | typeof REASONING_UNSET;
  isDefault: boolean;
};

function text(settings: Record<string, unknown>, field: string): string {
  const value = settings[field];
  return typeof value === "string" ? value : "";
}

function reasoningOf(value: unknown): LlmFormValues["reasoning"] {
  const parsed = ReasoningEffortSchema.safeParse(value);
  return parsed.success ? parsed.data : REASONING_UNSET;
}

/** A new connection's form; the account's first is its default whatever's
 * ticked (the server makes it so), so it starts ticked. */
export function emptyLlmForm({ first }: { first: boolean }): LlmFormValues {
  return { name: "", address: "", apiKey: "", model: "", reasoning: REASONING_UNSET, isDefault: first };
}

export function llmFormOf(connection: ConnectionWire): LlmFormValues {
  const settings = connection.settings ?? {};
  return {
    name: connection.name,
    address: text(settings, LLM_FIELD.ADDRESS),
    // A saved key comes back masked and is sent back so to keep it; none is "".
    apiKey: text(settings, LLM_FIELD.KEY),
    model: text(settings, LLM_FIELD.MODEL),
    reasoning: reasoningOf(settings[LLM_FIELD.REASONING]),
    isDefault: connection.is_default,
  };
}

/** Whether the connection has a key saved (sent back masked). */
export function hasSavedKey(connection: ConnectionWire | null): boolean {
  return text(connection?.settings ?? {}, LLM_FIELD.KEY) === MASKED;
}

/** The settings a save or a check sends: the key as typed, or masked to keep
 * the saved one; reasoning left unset isn't sent. */
export function llmSettingsOf(values: LlmFormValues) {
  return {
    api: OPENAI_COMPAT,
    [LLM_FIELD.ADDRESS]: values.address.trim(),
    [LLM_FIELD.KEY]: values.apiKey.trim(),
    [LLM_FIELD.MODEL]: values.model.trim(),
    [LLM_FIELD.REASONING]: values.reasoning === REASONING_UNSET ? null : values.reasoning,
  };
}

/** A save: an empty name leaves it to the server (a new one is named for its
 * host; an edit keeps its own), and the default is only ever asked for (it
 * moves off one by making another the default). */
export function llmWriteOf(values: LlmFormValues): ConnectionWrite {
  return {
    kind: LLM_KIND,
    name: values.name.trim() || null,
    is_default: values.isDefault || null,
    settings: llmSettingsOf(values),
  };
}

/** Make a saved connection the default, its settings as just read from the
 * server (a masked key keeps the saved one), so nothing else changes,
 * nothing is checked, and an edit made elsewhere isn't undone. */
export function madeDefaultWrite(connection: ConnectionWire): ConnectionWrite {
  return { kind: LLM_KIND, name: null, is_default: true, settings: connection.settings ?? {} };
}

/** What Save and Check connection need first: an address; a save, a default
 * model too (Check connection lists the models to pick it from); an edit, its
 * name (cleared, it would keep the old one). */
export function checkLlmForm(
  values: LlmFormValues,
  { forCheck = false, editing = false }: { forCheck?: boolean; editing?: boolean } = {},
): FormCheck {
  const check = newCheck();
  if (editing && !values.name.trim()) check.required.push(LLM_FIELD.NAME);
  if (!values.address.trim()) check.required.push(LLM_FIELD.ADDRESS);
  if (!forCheck && !values.model.trim()) check.required.push(LLM_FIELD.MODEL);
  return check;
}

const FIELD_OF: Record<keyof LlmFormValues, string> = {
  name: LLM_FIELD.NAME,
  address: LLM_FIELD.ADDRESS,
  apiKey: LLM_FIELD.KEY,
  model: LLM_FIELD.MODEL,
  reasoning: LLM_FIELD.REASONING,
  isDefault: LLM_FIELD.DEFAULT,
};

/** The fields an edit changed, so their messages clear (`withoutEdited`). */
export function editedLlmFields(before: LlmFormValues, after: LlmFormValues): string[] {
  return (Object.keys(FIELD_OF) as (keyof LlmFormValues)[])
    .filter((key) => before[key] !== after[key])
    .map((key) => FIELD_OF[key]);
}

/** The fields the drawer shows: a new connection shows only its name,
 * address and key until a check reached it. */
export function llmShownFields(reached: boolean): readonly string[] {
  return reached ? Object.values(LLM_FIELD) : [LLM_FIELD.NAME, LLM_FIELD.ADDRESS, LLM_FIELD.KEY];
}

/** A refusal split for the drawer: each shown field's message under its
 * box, anything else (a box not shown, changed meanwhile, a throttle) in the
 * footer. */
export function splitLlmRefusal(fields: Record<string, string>, message: string, shown: readonly string[]) {
  return splitRefusalBy(fields, message, (key) => shown.includes(key));
}

// Where the usual local LLM servers listen when the address names no port.
const LOCAL_PORTS = "Ollama uses :11434, LM Studio :1234, vLLM :8000.";
const API_PATH = "/v1";
const OLLAMA_NATIVE_PATH = "/api";
// Hosts an LLM server is usually reached at over plain http: an IP literal,
// a bare name, or a name under a local-only suffix (a guess for the hint,
// not where the server may connect, which its outbound policy decides).
const SELF_HOSTED_SUFFIXES = [".local", ".lan", ".internal", ".home.arpa", ".localhost"];
const IPV4 = /^\d{1,3}(\.\d{1,3}){3}$/;

/** Whether `host` looks like a server someone runs themselves (`urlPartsOf`'s host). */
export function looksSelfHosted(host: string): boolean {
  if (!host) return false;
  return (
    host.startsWith("[") ||
    IPV4.test(host) ||
    !host.includes(".") ||
    SELF_HOSTED_SUFFIXES.some((suffix) => host.endsWith(suffix))
  );
}

export type AddressHint = {
  /** The one action it offers, the address it would put in the box ("Did
   * you mean http://?"), or null. */
  fix: { label: string; address: string } | null;
  /** The rest of what stands out, each a sentence. */
  notes: string[];
};

/** What usually goes wrong with an address like this one, said before a
 * check: the scheme (a self-hosted one on https, a hosted one on http), a
 * self-hosted one with no port, Ollama's own API. Null when nothing stands
 * out (the field's own hint already says it usually ends in /v1). */
export function llmAddressHint(address: string): AddressHint | null {
  const { scheme, rest } = splitUrl(address);
  const { host, port, path } = urlPartsOf(rest);
  if (!host) return null;
  const selfHosted = looksSelfHosted(host);
  const other =
    selfHosted && scheme === URL_SCHEME.HTTPS
      ? URL_SCHEME.HTTP
      : !selfHosted && scheme === URL_SCHEME.HTTP
        ? URL_SCHEME.HTTPS
        : null;
  const fix = other ? { label: `Did you mean ${other}?`, address: other + rest.trim() } : null;
  const notes: string[] = [];
  if (selfHosted && !port) notes.push(`No port? ${LOCAL_PORTS}`);
  if (path.replace(/\/+$/, "") === OLLAMA_NATIVE_PATH) notes.push(`Ollama's OpenAI-compatible API is at ${API_PATH}.`);
  return fix || notes.length ? { fix, notes } : null;
}

/** The connection's host, as its row shows it ("ollama.example.com:11434"). */
export function llmHost(connection: ConnectionWire): string {
  return shownHost(text(connection.settings ?? {}, LLM_FIELD.ADDRESS));
}

export function llmDefaultModel(connection: ConnectionWire): string {
  return text(connection.settings ?? {}, LLM_FIELD.MODEL);
}

/** A connection's status as its row says it: the word, its tone, and the
 * reason behind it (what it couldn't reach, the problem it answered with). */
export type LlmStatus = { label: string; tone: StatusTone; reason: string | null };

export const LLM_STATUS = {
  NOT_CHECKED: "Not checked yet",
  CHECKING: "Checking…",
  REACHABLE: "Reachable",
  PROBLEM: "Problem",
  UNREACHABLE: "Can't reach",
} as const;

/** What its last check found (none: not checked yet). */
export function llmStatusOf(status: ConnectionStatusResponse | undefined): LlmStatus {
  if (!status?.checked_at) {
    const label = status?.checking ? LLM_STATUS.CHECKING : LLM_STATUS.NOT_CHECKED;
    return { label, tone: STATUS_TONE.NEUTRAL, reason: null };
  }
  if (!status.available) {
    return { label: LLM_STATUS.UNREACHABLE, tone: STATUS_TONE.WARNING, reason: status.unreachable_reason ?? null };
  }
  if (status.problem) return { label: LLM_STATUS.PROBLEM, tone: STATUS_TONE.WARNING, reason: status.problem };
  return { label: LLM_STATUS.REACHABLE, tone: STATUS_TONE.POSITIVE, reason: null };
}

/** A piece of a found address, `changed` where it differs from the typed one. */
export type AddressPart = { text: string; changed: boolean };

/** The address a check found (`answers_at`), split into its scheme, host,
 * port and path, each marked where it differs from `typed`. */
export function foundAddressParts(typed: string, found: string): AddressPart[] {
  const piecesOf = (address: string) => {
    try {
      const url = new URL(address);
      const path = url.pathname.replace(/\/+$/, "");
      return [`${url.protocol}//`, url.hostname, url.port ? `:${url.port}` : "", path];
    } catch {
      return null;
    }
  };
  const was = piecesOf(typed.trim());
  const now = piecesOf(found);
  if (!now) return [{ text: found, changed: false }];
  return now
    .map((text, at) => ({ text, changed: was !== null && was[at] !== text }))
    .filter((part) => part.text !== "");
}
