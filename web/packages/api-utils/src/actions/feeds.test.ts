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

  it("pages with the previous next_cursor", async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify({ items: [], next_cursor: null }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    const { feedActions, LIST_PAGE_SIZE } = await import("./feeds");

    await feedActions.items("f1", "01ABC");

    expect(String((fetchMock.mock.calls[0] as unknown as [string])[0])).toBe(
      `http://api.test/v1/feeds/f1/items?limit=${LIST_PAGE_SIZE}&after=01ABC`,
    );
  });

  it.each([
    ["adds a batch", (a: Actions) => a.addSources("f1", [SUB]), "POST", "/v1/feeds/f1/sources", { sources: [SUB] }],
    [
      "previews a batch",
      (a: Actions) => a.addSources("f1", [SUB], { dryRun: true }),
      "POST",
      "/v1/feeds/f1/sources?dry_run=true",
      { sources: [SUB] },
    ],
    ["checks before a feed exists", (a: Actions) => a.checkSources([SUB]), "POST", "/v1/feed-sources/check", { sources: [SUB] }],
    ["removes some", (a: Actions) => a.removeSources("f1", ["s1", "s2"]), "DELETE", "/v1/feeds/f1/sources", { ids: ["s1", "s2"] }],
    ["moves a feed", (a: Actions) => a.seekFeed("f1", "today", { dryRun: true }), "POST", "/v1/feeds/f1/sources/seek", { to: "today", dry_run: true }],
    ["moves one source", (a: Actions) => a.seekSource("s1", "2h"), "POST", "/v1/feed-sources/s1/seek", { to: "2h", dry_run: false }],
    ["edits with PUT", (a: Actions) => a.update("f1", EDIT), "PUT", "/v1/feeds/f1", EDIT],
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

