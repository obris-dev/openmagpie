import { afterEach, describe, expect, it, vi } from "vitest";

import { announceConnectionChanged, onConnectionChanged } from "./connection-channel";

/** A message posted on a BroadcastChannel arrives on the next turns of the
 * event loop, never in the same one. */
const delivered = () => new Promise((resolve) => setTimeout(resolve, 20));

describe("the connection channel between tabs", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("hears another tab's change, with its kind", async () => {
    const heard = vi.fn();
    const stop = onConnectionChanged(heard);
    announceConnectionChanged({ kind: "openbower" });
    await delivered();
    stop();
    expect(heard).toHaveBeenCalledExactlyOnceWith({ kind: "openbower" });
  });

  it("hears nothing once stopped", async () => {
    const heard = vi.fn();
    onConnectionChanged(heard)();
    announceConnectionChanged({ kind: "openbower" });
    await delivered();
    expect(heard).not.toHaveBeenCalled();
  });

  it("says and hears nothing where the browser has no channel", () => {
    vi.stubGlobal("BroadcastChannel", undefined);
    expect(() => announceConnectionChanged({ kind: "openbower" })).not.toThrow();
    expect(onConnectionChanged(vi.fn())).toBeTypeOf("function");
  });
});
