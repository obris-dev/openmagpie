import { describe, expect, it } from "vitest";

import { NewWebhookPick } from "./send-to-pick";

const listed = (...ids: string[]) => ids.map((id) => ({ id }));

describe("NewWebhookPick", () => {
  it("picks the webhook New webhook created, once a read holds it", () => {
    const pick = new NewWebhookPick();
    pick.opened();
    pick.heard("w1", true);
    expect(pick.landed(listed("w0"))).toBeNull(); // a read from before the save
    expect(pick.landed(listed("w1", "w0"))).toBe("w1");
    expect(pick.landed(listed("w1", "w0"))).toBeNull(); // once
  });

  it("keeps the pick when the read carrying it is replaced or fails", () => {
    const pick = new NewWebhookPick();
    pick.opened();
    pick.heard("w1", true);
    // The read started on the message never lands (a later one replaced it,
    // or it failed): the next read to land picks it.
    expect(pick.landed(listed("w1"))).toBe("w1");
  });

  it("picks nothing it didn't ask for", () => {
    const pick = new NewWebhookPick();
    pick.heard("w1", true); // New webhook not opened from here
    expect(pick.landed(listed("w1"))).toBeNull();
    pick.opened();
    pick.heard("w0", false); // an edit, not a new one
    expect(pick.landed(listed("w0"))).toBeNull();
  });

  it("drops the pick when something else is chosen first", () => {
    const pick = new NewWebhookPick();
    pick.opened();
    pick.heard("w1", true);
    pick.choseOther();
    expect(pick.landed(listed("w1"))).toBeNull();
  });
});
