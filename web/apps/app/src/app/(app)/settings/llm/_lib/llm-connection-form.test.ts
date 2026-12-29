import { describe, expect, it } from "vitest";
import type { ConnectionStatusResponse, ConnectionWire } from "@magpie/schema";

import {
  LLM_FIELD,
  LLM_STATUS,
  NAME_MAX,
  REASONING_UNSET,
  checkLlmForm,
  editedLlmFields,
  llmAddressHint,
  emptyLlmForm,
  foundAddressParts,
  hasSavedKey,
  llmFormOf,
  llmHost,
  llmShownFields,
  llmStatusOf,
  looksSelfHosted,
  splitLlmRefusal,
  llmWriteOf,
  madeDefaultWrite,
} from "./llm-connection-form";

const SAVED: ConnectionWire = {
  id: "c1",
  kind: "llm",
  name: "Home",
  is_default: false,
  user_id: "u1",
  created_at: null,
  updated_at: null,
  settings: {
    api: "openai_compat",
    base_url: "http://ollama.example.com:11434/v1",
    api_key: "***",
    default_model: "m1",
    reasoning_effort: "low",
  },
};

describe("the LLM connection form", () => {
  it("reads a saved connection, its key kept masked", () => {
    expect(llmFormOf(SAVED)).toEqual({
      name: "Home",
      address: "http://ollama.example.com:11434/v1",
      apiKey: "***",
      model: "m1",
      reasoning: "low",
      isDefault: false,
    });
    expect(hasSavedKey(SAVED)).toBe(true);
    expect(hasSavedKey({ ...SAVED, settings: { ...SAVED.settings, api_key: "" } })).toBe(false);
  });

  it("takes the name's limit from the contract", () => {
    expect(NAME_MAX).toBe(255);
  });

  it("starts ticked as the default only for the account's first", () => {
    expect(emptyLlmForm({ first: true }).isDefault).toBe(true);
    expect(emptyLlmForm({ first: false }).isDefault).toBe(false);
  });

  it("leaves an empty name, the default unticked and reasoning unset to the server", () => {
    const values = { ...llmFormOf(SAVED), name: "  ", reasoning: REASONING_UNSET } as const;
    expect(llmWriteOf(values)).toEqual({
      kind: "llm",
      name: null,
      is_default: null,
      settings: {
        api: "openai_compat",
        base_url: "http://ollama.example.com:11434/v1",
        api_key: "***",
        default_model: "m1",
        reasoning_effort: null,
      },
    });
    expect(llmWriteOf({ ...values, isDefault: true }).is_default).toBe(true);
  });

  it("makes one the default with its settings as read, so nothing else changes", () => {
    expect(madeDefaultWrite(SAVED)).toEqual({ kind: "llm", name: null, is_default: true, settings: SAVED.settings });
  });

  it("needs an address and a default model first", () => {
    expect(checkLlmForm(emptyLlmForm({ first: false })).required).toEqual([LLM_FIELD.ADDRESS, LLM_FIELD.MODEL]);
    expect(checkLlmForm(llmFormOf(SAVED)).required).toEqual([]);
    // Check connection lists the models to pick from, so it needs only the address.
    expect(checkLlmForm(emptyLlmForm({ first: false }), { forCheck: true }).required).toEqual([LLM_FIELD.ADDRESS]);
    // An edit's name can't be cleared: the server would keep the old one.
    const unnamed = { ...llmFormOf(SAVED), name: " " };
    expect(checkLlmForm(unnamed).required).toEqual([]);
    expect(checkLlmForm(unnamed, { editing: true }).required).toEqual([LLM_FIELD.NAME]);
  });

  it("files a refusal under a box only while that box is shown", () => {
    const fields = { [LLM_FIELD.MODEL]: "Pick a model.", [LLM_FIELD.ADDRESS]: "Can't reach it." };
    const before = splitLlmRefusal(fields, "Refused.", llmShownFields(false));
    expect(before.fields).toEqual({ [LLM_FIELD.ADDRESS]: "Can't reach it." });
    expect(before.footer).toContain("Pick a model.");
    expect(splitLlmRefusal(fields, "Refused.", llmShownFields(true)).fields).toEqual(fields);
  });

  it("guesses a server someone runs themselves from its host", () => {
    for (const host of ["192.168.1.51", "localhost", "ollama", "gpu-box.local", "host.docker.internal", "[::1]"]) {
      expect(looksSelfHosted(host), host).toBe(true);
    }
    // A public IP is a guess too: it's usually a box someone runs.
    expect(looksSelfHosted("203.0.113.7")).toBe(true);
    for (const host of ["api.openai.com", "llm.example.com", ""]) expect(looksSelfHosted(host), host).toBe(false);
  });

  it("hints at what usually goes wrong with an address", () => {
    const notes = (address: string) => llmAddressHint(address)?.notes.join(" ");
    expect(notes("http://192.168.1.51")).toContain("No port");
    // No /v1 alone isn't a note: the field's own hint says it.
    expect(llmAddressHint("http://192.168.1.51:11434")).toBeNull();
    // Localhost isn't a note: a failed check's own words say what applies.
    expect(llmAddressHint("http://localhost:11434/v1")).toBeNull();
    expect(notes("http://192.168.1.51:11434/api")).toContain("Ollama's OpenAI-compatible API");
    // The scheme is suggested with the address it would put in the box, never switched.
    expect(llmAddressHint("https://192.168.1.51:11434/v1")?.fix).toEqual({
      label: "Did you mean http://?",
      address: "http://192.168.1.51:11434/v1",
    });
    expect(llmAddressHint("http://api.openai.com/v1")?.fix?.address).toBe("https://api.openai.com/v1");
    expect(llmAddressHint("http://192.168.1.51")?.fix).toBeNull();
    // A sign-in or a trailing dot doesn't hide the host.
    expect(llmAddressHint("https://me:pw@192.168.1.51:11434/v1")?.fix?.label).toBe("Did you mean http://?");
    expect(llmAddressHint("http://192.168.1.51:11434/v1")).toBeNull();
    expect(llmAddressHint("https://api.openai.com/v1")).toBeNull();
    expect(llmAddressHint("https://llm.example.com/openai/v1")).toBeNull();
    expect(llmAddressHint("")).toBeNull();
  });

  it("names the fields an edit changed", () => {
    const before = llmFormOf(SAVED);
    expect(editedLlmFields(before, { ...before, model: "m2", isDefault: true })).toEqual([
      LLM_FIELD.MODEL,
      LLM_FIELD.DEFAULT,
    ]);
  });

  it("shows the host it reaches", () => {
    expect(llmHost(SAVED)).toBe("ollama.example.com:11434");
  });
});

describe("an address a check found", () => {
  const changed = (typed: string, found: string) =>
    foundAddressParts(typed, found)
      .filter((part) => part.changed)
      .map((part) => part.text);

  it("marks only what differs from what was typed", () => {
    // FAILS (the fix hidden in a whole address) if unchanged parts are marked, or the change isn't.
    expect(changed("http://192.168.1.51/v1", "http://192.168.1.51:11434/v1")).toEqual([":11434"]);
    expect(changed("https://localhost:11434/v1", "http://localhost:11434/v1")).toEqual(["http://"]);
    expect(changed("http://localhost:11434/api", "http://localhost:11434/v1")).toEqual(["/v1"]);
    expect(changed("http://localhost:11434", "http://localhost:11434/v1")).toEqual(["/v1"]);
  });

  it("reads back as the found address", () => {
    const found = "http://[::1]:8000/v1";
    expect(foundAddressParts("http://[::1]/v1", found).map((part) => part.text).join("")).toBe(found);
  });
});

describe("an LLM connection's status", () => {
  const unchecked: ConnectionStatusResponse = {
    available: false,
    checked_at: null,
    checking: false,
    field: null,
    problem: null,
    unreachable_reason: null,
  };
  const checked: ConnectionStatusResponse = { ...unchecked, available: true, checked_at: "2026-12-29T10:00:00Z" };

  it("says not checked yet, or checking, before its first check", () => {
    expect(llmStatusOf(undefined).label).toBe(LLM_STATUS.NOT_CHECKED);
    expect(llmStatusOf({ ...unchecked, checking: true }).label).toBe(LLM_STATUS.CHECKING);
  });

  it("says reachable, a problem it answered with, or what it couldn't reach", () => {
    expect(llmStatusOf(checked)).toMatchObject({ label: LLM_STATUS.REACHABLE, reason: null });
    expect(llmStatusOf({ ...checked, problem: "doesn't serve m1" })).toMatchObject({
      label: LLM_STATUS.PROBLEM,
      reason: "doesn't serve m1",
    });
    expect(llmStatusOf({ ...checked, available: false, unreachable_reason: "timed out" })).toMatchObject({
      label: LLM_STATUS.UNREACHABLE,
      reason: "timed out",
    });
  });
});
