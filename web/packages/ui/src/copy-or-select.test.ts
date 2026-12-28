import { describe, expect, it, vi } from "vitest";

import { COPY_OUTCOME, copyOrSelect } from "./copy-or-select";

describe("copying, or selecting when the browser refuses", () => {
  it("copies and leaves the selection alone", async () => {
    const select = vi.fn();
    const outcome = await copyOrSelect(() => Promise.resolve(), select);
    expect(outcome).toBe(COPY_OUTCOME.COPIED);
    expect(select).not.toHaveBeenCalled();
  });

  it("selects the text when the clipboard write is refused", async () => {
    const select = vi.fn();
    const outcome = await copyOrSelect(
      () => Promise.reject(new DOMException("denied", "NotAllowedError")),
      select,
    );
    expect(outcome).toBe(COPY_OUTCOME.SELECTED);
    expect(select).toHaveBeenCalledOnce();
  });
});
