import { afterEach, describe, expect, it, vi } from "vitest";

import { announceSignalSaved, onSignalSaved } from "./signal-channel";

/** A message posted on a BroadcastChannel arrives on the next turns of the
 * event loop, never in the same one. */
const delivered = () => new Promise((resolve) => setTimeout(resolve, 20));

describe("the signal channel between tabs", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("hears another tab's save, with whether it was new", async () => {
    const heard = vi.fn();
    const stop = onSignalSaved(heard);
    announceSignalSaved({ id: "s1", created: true });
    await delivered();
    stop();
    expect(heard).toHaveBeenCalledExactlyOnceWith({ id: "s1", created: true });
  });

  it("hears nothing once stopped", async () => {
    const heard = vi.fn();
    onSignalSaved(heard)();
    announceSignalSaved({ id: "s1", created: false });
    await delivered();
    expect(heard).not.toHaveBeenCalled();
  });

  it("says and hears nothing where the browser has no channel", () => {
    vi.stubGlobal("BroadcastChannel", undefined);
    const heard = vi.fn();
    const stop = onSignalSaved(heard);
    expect(() => announceSignalSaved({ id: "s1", created: true })).not.toThrow();
    stop();
    expect(heard).not.toHaveBeenCalled();
  });
});
