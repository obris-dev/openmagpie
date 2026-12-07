// Watch actions: the URL each one sends, and the shape it reads back.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const PAGE = {
  items: [
    {
      id: "w1",
      name: "Leads",
      is_active: true,
      user_id: "u1",
      feed_ids: ["f1"],
      feeds: [{ id: "f1", name: "Homelab" }],
      steps: [{ kind: "semantic_filter", delivery: null }, { kind: "webhook", delivery: "digest" }],
    },
  ],
  next_cursor: null,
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

describe("watchActions", () => {
  it("lists a page after a cursor, with each row's feeds and steps", async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify(PAGE), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    const { watchActions } = await import("./watches");

    const result = await watchActions.list("w0");

    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("http://api.test/v1/watches?limit=50&after=w0");
    expect(init.method ?? "GET").toBe("GET");
    expect(result.status).toBe("ok");
    if (result.status === "ok") expect(result.data.items?.[0]?.steps?.[1]).toEqual({ kind: "webhook", delivery: "digest" });
  });
});
