import { afterEach, describe, expect, it, vi } from "vitest";

import { announceWebhookSaved, onWebhookSaved } from "./webhook-channel";

/** A message posted on a BroadcastChannel arrives on the next turns of the
 * event loop, never in the same one. */
const delivered = () => new Promise((resolve) => setTimeout(resolve, 20));

describe("the webhook channel between tabs", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("hears another tab's save, with whether it was new", async () => {
    const heard = vi.fn();
    const stop = onWebhookSaved(heard);
    announceWebhookSaved({ id: "wh1", created: true });
    await delivered();
    stop();
    expect(heard).toHaveBeenCalledExactlyOnceWith({ id: "wh1", created: true });
  });

  it("hears nothing once stopped", async () => {
    const heard = vi.fn();
    onWebhookSaved(heard)();
    announceWebhookSaved({ id: "wh1", created: false });
    await delivered();
    expect(heard).not.toHaveBeenCalled();
  });

  it("says and hears nothing where the browser has no channel", () => {
    vi.stubGlobal("BroadcastChannel", undefined);
    const heard = vi.fn();
    const stop = onWebhookSaved(heard);
    expect(() => announceWebhookSaved({ id: "wh1", created: true })).not.toThrow();
    stop();
    expect(heard).not.toHaveBeenCalled();
  });
});
