// The server-side read every page's first paint goes through: which
// response means notFound(), which a session resume, which the error boundary.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { z } from "zod";

vi.mock("server-only", () => ({}));

const Feed = z.object({ id: z.string() });

function answer(status: number, body?: unknown) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response(body === undefined ? null : JSON.stringify(body), { status })),
  );
}

async function read() {
  const { fetchParsedWithCookie } = await import("./server");
  return fetchParsedWithCookie("/v1/feeds/f1", "auth_token=t", Feed);
}

beforeEach(() => {
  vi.stubEnv("NEXT_PUBLIC_API_URL", "http://api.test");
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
});

describe("fetchParsedWithCookie", () => {
  it("parses a good body", async () => {
    answer(200, { id: "f1" });
    expect(await read()).toEqual({ status: "ok", data: { id: "f1" } });
  });

  it("forwards the cookie and never caches", async () => {
    answer(200, { id: "f1" });
    await read();
    const init = vi.mocked(fetch).mock.calls[0]?.[1];
    expect(init?.headers).toEqual({ cookie: "auth_token=t" });
    expect(init?.cache).toBe("no-store");
  });

  it("reads only a 404 as missing", async () => {
    answer(404, { error: "not_found" });
    expect(await read()).toEqual({ status: "missing" });
  });

  it.each([401, 403])("throws on %i with the digest the error boundary resumes on", async (status) => {
    answer(status);
    const { isSessionLapsed } = await import("./session-lapse");
    const thrown = await read().catch((error: unknown) => error);
    expect(thrown).toBeInstanceOf(Error);
    expect(isSessionLapsed(thrown as Error & { digest?: string })).toBe(true);
  });

  it("reads a server failure as an error, not missing", async () => {
    answer(503);
    expect(await read()).toMatchObject({ status: "error" });
  });

  it("reads an off-contract body as an error", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    answer(200, { name: "no id" });
    expect(await read()).toMatchObject({ status: "error" });
  });

  it("reads an unreachable API as an error", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => Promise.reject(new TypeError("fetch failed"))));
    expect(await read()).toMatchObject({ status: "error" });
  });
});

describe("fetchWatchSummaryWithCookie", () => {
  it("reads the watch's summary route", async () => {
    const summary = { window: "7d", since: "2026-12-01T00:00:00Z", until: null, steps: [] };
    answer(200, summary);
    const { fetchWatchSummaryWithCookie } = await import("./server");
    expect(await fetchWatchSummaryWithCookie("auth_token=t", "w1")).toMatchObject({ status: "ok", data: summary });
    expect(vi.mocked(fetch).mock.calls[0]?.[0]).toBe("http://api.test/v1/watches/w1/summary");
  });
});

describe("fetchActivitySummaryWithCookie", () => {
  it("reads the summary over the range and watch, the range by when runs finished", async () => {
    const summary = { window: null, since: "2026-12-01T00:00:00Z", until: null, figures: {}, watches: [], setup: {} };
    answer(200, summary);
    const { fetchActivitySummaryWithCookie } = await import("./server");
    expect(await fetchActivitySummaryWithCookie("auth_token=t", { since: "30d", watch: "w1" })).toMatchObject({
      status: "ok",
    });
    expect(vi.mocked(fetch).mock.calls[0]?.[0]).toBe(
      "http://api.test/v1/activity/summary?completed_since=30d&watch=w1",
    );
  });
});

describe("fetchActivityPageWithCookie", () => {
  it("reads a list's first page; another account's watch is missing", async () => {
    answer(200, { items: [], next_cursor: null });
    const { fetchActivityPageWithCookie } = await import("./server");
    expect(await fetchActivityPageWithCookie("auth_token=t", "delivered")).toMatchObject({ status: "ok" });
    expect(vi.mocked(fetch).mock.calls[0]?.[0]).toBe("http://api.test/v1/activity?limit=50&outcome=delivered");
    answer(404, { error: "not_found", detail: "no watch w9" });
    expect(await fetchActivityPageWithCookie("auth_token=t", "delivered", { watch: "w9" })).toEqual({
      status: "missing",
    });
  });
});
