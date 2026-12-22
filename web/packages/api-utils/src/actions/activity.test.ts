// Activity actions: the URL each one sends.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

beforeEach(() => {
  vi.stubEnv("NEXT_PUBLIC_API_URL", "http://api.test");
  vi.stubGlobal("window", {});
  vi.stubGlobal("navigator", {});
});

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
});

describe("activityActions", () => {
  it("reads one list over a range and a watch, page after page", async () => {
    const page = { items: [], next_cursor: null, watches: {}, actions: {}, feed_items: {}, feeds: {} };
    const fetchMock = vi.fn(async () => new Response(JSON.stringify(page), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    const { activityActions } = await import("./activity");

    const result = await activityActions.list("filtered_out", "c9", { since: "30d", watch: "w1" });

    const [url] = fetchMock.mock.calls[0] as unknown as [string];
    expect(url).toBe("http://api.test/v1/activity?limit=50&outcome=filtered_out&completed_since=30d&watch=w1&after=c9");
    expect(result.status).toBe("ok");
  });

  it("asks for the list alone when nothing narrows it", async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify({ items: [] }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    const { activityActions } = await import("./activity");

    await activityActions.list("waiting");

    const [url] = fetchMock.mock.calls[0] as unknown as [string];
    expect(url).toBe("http://api.test/v1/activity?limit=50&outcome=waiting");
  });

  it("reads the figures over time in the reader's zone, over the range and watch", async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify({ tz: "America/New_York", bucket: "day", points: [] }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    const { activityActions } = await import("./activity");

    const result = await activityActions.series({ since: "30d", watch: "w1" }, "America/New_York");

    const [url] = fetchMock.mock.calls[0] as unknown as [string];
    expect(url).toBe("http://api.test/v1/activity/series?completed_since=30d&watch=w1&tz=America%2FNew_York");
    expect(result.status).toBe("ok");
  });
});
