// Feed actions: the URL and body each one sends.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const FEED_VIEW = {
  id: "f1",
  name: "HN",
  kind: "curated",
  is_active: false,
  poll_interval_seconds: 300,
  user_id: "u1",
};

beforeEach(() => {
  vi.stubEnv("NEXT_PUBLIC_API_URL", "http://api.test");
  vi.stubGlobal("window", {});
  vi.stubGlobal("navigator", {});
});

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
});

describe("feedActions", () => {
  it("pauses with a PATCH of is_active", async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify(FEED_VIEW), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    const { feedActions } = await import("./feeds");

    const result = await feedActions.setActive("f1", false);

    expect(result.status).toBe("ok");
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("http://api.test/v1/feeds/f1?sources=none");
    expect(init.method).toBe("PATCH");
    expect(JSON.parse(String(init.body))).toEqual({ is_active: false });
  });

  it("pages with the previous next_cursor", async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify({ items: [], next_cursor: null }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    const { feedActions, LIST_PAGE_SIZE } = await import("./feeds");

    await feedActions.items("f1", "01ABC");

    expect(String((fetchMock.mock.calls[0] as unknown as [string])[0])).toBe(
      `http://api.test/v1/feeds/f1/items?limit=${LIST_PAGE_SIZE}&after=01ABC`,
    );
  });
});
