// Watch actions: the URL each one sends.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const PAGE = {
  items: [
    {
      id: "w1",
      name: "Leads",
      is_active: true,
      user_id: "u1",
      feed_ids: ["f1"],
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
  it("lists a page after a cursor", async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify(PAGE), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    const { watchActions } = await import("./watches");

    const result = await watchActions.list("w0");

    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("http://api.test/v1/watches?limit=50&after=w0");
    expect(init.method ?? "GET").toBe("GET");
    expect(result.status).toBe("ok");
    if (result.status === "ok") expect(result.data.items?.[0]?.name).toBe("Leads");
  });

  it("reads a step's runs narrowed to a tab, page after page", async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify({ items: [], next_cursor: null }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    const { watchActions } = await import("./watches");

    await watchActions.stepRuns("s1", "r9", { state: ["failed", "errored"], finished: true, completed_since: "7d" });

    const [url] = fetchMock.mock.calls[0] as unknown as [string];
    expect(url).toBe("http://api.test/v1/actions/s1/activity?limit=50&state=failed%2Cerrored&finished=true&completed_since=7d&after=r9");
  });
});
