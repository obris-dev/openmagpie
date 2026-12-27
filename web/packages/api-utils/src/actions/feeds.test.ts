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

type Actions = typeof import("./feeds").feedActions;
const SUB = { spec: { kind: "reddit_subreddit", subreddit: "selfhosted" } };
const EDIT = { name: "HN", poll_interval_seconds: 300, is_active: false, data: { retention_days: 30 } };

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

  it("resumes and resyncs with one PATCH", async () => {
    const answer = { ...FEED_VIEW, is_active: true, resynced_to: "2026-01-01T00:00:00Z" };
    const fetchMock = vi.fn(async () => new Response(JSON.stringify(answer), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    const { feedActions } = await import("./feeds");

    const result = await feedActions.resume("f1", "2h");

    expect(result.status === "ok" && result.data.resynced_to).toBe("2026-01-01T00:00:00Z");

    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("http://api.test/v1/feeds/f1?sources=none");
    expect(init.method).toBe("PATCH");
    expect(JSON.parse(String(init.body))).toEqual({ is_active: true, resync_from: "2h" });
  });

  it("reads an answer with no resynced_to as null: the sources weren't moved", async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify({ ...FEED_VIEW, is_active: true }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    const { feedActions } = await import("./feeds");

    const result = await feedActions.resume("f1", "2h");

    expect(result.status === "ok" && result.data.resynced_to).toBeNull();
  });

  it("searches feeds by name, page after page", async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify({ items: [], next_cursor: null }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    const { feedActions } = await import("./feeds");

    await feedActions.search("show hn", "f9");
    await feedActions.search("");

    const urls = fetchMock.mock.calls.map((call) => (call as unknown as [string])[0]);
    expect(urls).toEqual(["http://api.test/v1/feeds?limit=50&q=show+hn&after=f9", "http://api.test/v1/feeds?limit=50"]);
  });

  it("pages with the previous next_cursor", async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify({ items: [], next_cursor: null }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    const { feedActions } = await import("./feeds");
    const { LIST_PAGE_SIZE } = await import("../routes");

    await feedActions.items("f1", "01ABC");

    expect(String((fetchMock.mock.calls[0] as unknown as [string])[0])).toBe(
      `http://api.test/v1/feeds/f1/items?limit=${LIST_PAGE_SIZE}&after=01ABC`,
    );
  });

  it("pages a feed's watches", async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify({ items: [], next_cursor: null }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    const { feedActions } = await import("./feeds");
    const { LIST_PAGE_SIZE } = await import("../routes");

    const result = await feedActions.watches("f1", "01ABC");

    expect(result.status).toBe("ok");
    expect(String((fetchMock.mock.calls[0] as unknown as [string])[0])).toBe(
      `http://api.test/v1/feeds/f1/watches?limit=${LIST_PAGE_SIZE}&after=01ABC`,
    );
  });

  it.each([
    ["checks before a feed exists", (a: Actions) => a.checkSources([SUB]), "POST", "/v1/feed-sources/check", { sources: [SUB] }],
    ["removes some", (a: Actions) => a.removeSources("f1", { ids: ["s1", "s2"] }), "DELETE", "/v1/feeds/f1/sources", { ids: ["s1", "s2"] }],
    ["removes every one", (a: Actions) => a.removeSources("f1", { all: true }), "DELETE", "/v1/feeds/f1/sources", { all: true }],
    ["resyncs a feed", (a: Actions) => a.seekFeed("f1", "today", { dryRun: true }), "POST", "/v1/feeds/f1/sources/seek", { to: "today", dry_run: true }],
    ["resyncs some sources", (a: Actions) => a.seekFeed("f1", "2h", { ids: ["s1", "s2"] }), "POST", "/v1/feeds/f1/sources/seek", { to: "2h", dry_run: false, ids: ["s1", "s2"] }],
    ["edits with PUT", (a: Actions) => a.update("f1", EDIT), "PUT", "/v1/feeds/f1", EDIT],
    ["edits settings and sources together", (a: Actions) => a.update("f1", { ...EDIT, sources: [SUB] }), "PUT", "/v1/feeds/f1?replace_sources=true", { ...EDIT, sources: [SUB] }],
  ] as const)("%s", async (_name, call, method, path, body) => {
    const fetchMock = vi.fn(async () => new Response("{}", { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    const { feedActions } = await import("./feeds");

    await call(feedActions);

    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe(`http://api.test${path}`);
    expect(init.method).toBe(method);
    expect(JSON.parse(String(init.body))).toEqual(body);
  });

  it("reads the source kinds with GET", async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify({ items: [] }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    const { feedActions } = await import("./feeds");

    await feedActions.sourceKinds();

    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("http://api.test/v1/source-kinds");
    expect(init.method ?? "GET").toBe("GET");
  });

  it("hands a refused write's field errors to the caller", async () => {
    const refusal = { name: ["This field may not be blank."] };
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(refusal), { status: 400 })));
    const { feedActions } = await import("./feeds");

    const result = await feedActions.create({ ...EDIT, sources: [] });

    expect(result).toMatchObject({ status: "error", reason: "refused", body: refusal });
  });

  it("hands a refused delete's watches to the caller", async () => {
    const refusal = { error: "feed_in_use", detail: "Used by 1 watch (Leads).", watches: [{ id: "w1", name: "Leads" }] };
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(refusal), { status: 409 })));
    const { feedActions } = await import("./feeds");

    const result = await feedActions.remove("f1");

    expect(result).toMatchObject({ status: "error", code: "feed_in_use", message: "Used by 1 watch (Leads).", body: refusal });
  });
});

