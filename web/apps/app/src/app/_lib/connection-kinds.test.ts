import { afterEach, describe, expect, it, vi } from "vitest";
import { CONNECTION_CARDINALITIES, CONNECTION_KIND_FACTS } from "@magpie/schema";

import {
  CARDINALITY,
  CONNECTION_KINDS_WEB,
  connectionSavedChannel,
  isListedConnectionKind,
  keepsADefault,
} from "./connection-kinds";

const KINDS = Object.keys(CONNECTION_KIND_FACTS) as (keyof typeof CONNECTION_KIND_FACTS)[];

/** A message posted on a BroadcastChannel arrives on the next turns of the
 * event loop, never in the same one. */
const delivered = () => new Promise((resolve) => setTimeout(resolve, 20));

describe("connection-kinds", () => {
  it("names every cardinality the contract has", () => {
    expect(Object.values(CARDINALITY).sort()).toEqual([...CONNECTION_CARDINALITIES].sort());
  });

  it("lists every kind an account keeps several of and a step names, and only those", () => {
    const listed = KINDS.filter(
      (kind) =>
        CONNECTION_KIND_FACTS[kind].cardinality !== CARDINALITY.ONE && CONNECTION_KIND_FACTS[kind].stepResource !== null,
    );
    expect(Object.keys(CONNECTION_KINDS_WEB).sort()).toEqual(listed.sort());
    expect(isListedConnectionKind("openbower")).toBe(false);
    expect(isListedConnectionKind("nope")).toBe(false);
  });

  it("keeps a default only where the contract says so", () => {
    expect(keepsADefault("llm")).toBe(true);
    expect(keepsADefault("slack")).toBe(false);
  });
});

describe("a connection kind's saved channel between tabs", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("hears another tab's save of its kind only", async () => {
    const llm = vi.fn();
    const slack = vi.fn();
    const stopLlm = connectionSavedChannel("llm").on(llm);
    const stopSlack = connectionSavedChannel("slack").on(slack);
    connectionSavedChannel("llm").announce({ id: "c1", created: true });
    await delivered();
    stopLlm();
    stopSlack();
    expect(llm).toHaveBeenCalledExactlyOnceWith({ id: "c1", created: true });
    expect(slack).not.toHaveBeenCalled();
  });

  it("says and hears nothing where the browser has no channel", () => {
    vi.stubGlobal("BroadcastChannel", undefined);
    expect(() => connectionSavedChannel("slack").announce({ id: "c1", created: false })).not.toThrow();
    expect(connectionSavedChannel("slack").on(vi.fn())).toBeTypeOf("function");
  });
});
