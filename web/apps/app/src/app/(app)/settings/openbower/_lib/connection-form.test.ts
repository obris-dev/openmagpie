import { describe, expect, it } from "vitest";

import { FAILURE, NOT_FOUND_CODE, RESULT } from "@magpie/api-utils";

import {
  STALE,
  checkConnectionForm,
  connectionFormOf,
  connectionHost,
  connectionSettingsOf,
  editedConnectionFields,
  splitConnectionRefusal,
  staleOf,
} from "./connection-form";

const SAVED = {
  id: "c1",
  kind: "openbower",
  name: "",
  is_default: false,
  settings: { server_url: "https://openbower.example.com:8443", api_key: "***" },
  user_id: "u1",
  created_at: null,
  updated_at: null,
};

describe("the OpenBower connection's form", () => {
  it("starts a saved one from its address and the key masked, so a save keeps it", () => {
    const values = connectionFormOf(SAVED);
    expect(values).toEqual({ serverUrl: "https://openbower.example.com:8443", apiKey: "***" });
    expect(connectionSettingsOf(values)).toEqual({ server_url: "https://openbower.example.com:8443", api_key: "***" });
  });

  it("starts a new one empty, both boxes required", () => {
    const values = connectionFormOf(null);
    expect(checkConnectionForm(values).required).toEqual(["server_url", "api_key"]);
    expect(checkConnectionForm({ serverUrl: " https://o.example.com ", apiKey: "k" }).required).toEqual([]);
  });

  it("names the host the status line shows", () => {
    expect(connectionHost(SAVED)).toBe("openbower.example.com:8443");
  });
});

describe("a refusal that means the page is out of date", () => {
  it("is disconnected for a 404 and connected for the kind already taken", () => {
    expect(staleOf({ status: RESULT.ERROR, reason: FAILURE.MISSING, code: NOT_FOUND_CODE, message: "" })).toBe(STALE.DISCONNECTED);
    expect(staleOf({ status: RESULT.ERROR, reason: FAILURE.REFUSED, message: "", body: { kind: ["OpenBower is already connected"] } })).toBe(
      STALE.CONNECTED,
    );
  });

  it("is nothing for a refusal the form shows itself", () => {
    expect(staleOf({ status: RESULT.ERROR, reason: FAILURE.REFUSED, message: "", body: { api_key: ["OpenBower didn't accept this key."] } })).toBeNull();
    expect(staleOf({ status: RESULT.ERROR, reason: FAILURE.REFUSED, message: "", body: { detail: "changed meanwhile" } })).toBeNull();
  });
});

describe("the drawer's messages", () => {
  it("clears only the edited setting's message", () => {
    const before = { serverUrl: "https://o.example.com", apiKey: "***" };
    expect(editedConnectionFields(before, { ...before, apiKey: "k2" })).toEqual(["api_key"]);
    expect(editedConnectionFields(before, before)).toEqual([]);
  });

  it("puts each setting's refusal under its box and anything else in the footer", () => {
    expect(splitConnectionRefusal({ api_key: "Key refused.", detail_x: "Changed meanwhile." }, "fallback")).toEqual({
      fields: { api_key: "Key refused." },
      footer: "Changed meanwhile.",
    });
    // A refusal naming no setting says the response's own words.
    expect(splitConnectionRefusal({}, "Try again later.")).toEqual({ fields: {}, footer: "Try again later." });
  });
});
