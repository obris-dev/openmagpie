// The request funnel and its session refresh, against a scripted fetch.
// What they promise: a 401 refreshes once and replays once; only a 401 from
// the refresh signs out; concurrent 401s share one refresh; the server side
// never refreshes.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { z } from "zod";

const API = "http://api.test";
const ME = "/v1/auth/me";
const REFRESH = "/v1/auth/session/refresh";
const User = z.object({ email: z.string() });

type Reply = { status: number; body?: unknown } | "network";

let replies: Map<string, Reply[]>;
let calls: string[];

function script(path: string, ...answers: Reply[]) {
  replies.set(path, [...(replies.get(path) ?? []), ...answers]);
}

async function fakeFetch(input: string | URL | Request): Promise<Response> {
  const path = new URL(String(input)).pathname;
  calls.push(path);
  const reply = replies.get(path)?.shift();
  if (!reply) throw new Error(`no scripted reply for ${path}`);
  if (reply === "network") throw new TypeError("fetch failed");
  const body = reply.body === undefined ? null : JSON.stringify(reply.body);
  return new Response(body, { status: reply.status, headers: { "Content-Type": "application/json" } });
}

// A fresh module per test: the in-flight refresh is module state.
async function funnel() {
  vi.resetModules();
  const request = await import("./request");
  const { RESULT } = await import("./result");
  return { ...request, RESULT };
}

beforeEach(() => {
  replies = new Map();
  calls = [];
  vi.stubEnv("NEXT_PUBLIC_API_URL", API);
  vi.stubGlobal("fetch", vi.fn(fakeFetch));
  // A browser without Web Locks: the unlocked path, deterministic here.
  vi.stubGlobal("window", {});
  vi.stubGlobal("navigator", {});
});

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
});

describe("request", () => {
  it("refreshes a lapsed session and replays the request", async () => {
    const { request, RESULT } = await funnel();
    script(ME, { status: 401 }, { status: 200, body: { email: "a@example.com" } });
    script(REFRESH, { status: 200 });

    const result = await request(ME, User);

    expect(result).toEqual({ status: RESULT.OK, data: { email: "a@example.com" } });
    expect(calls).toEqual([ME, REFRESH, ME]);
  });

  it("signs out only when the refresh itself is refused with a 401", async () => {
    const { request, RESULT } = await funnel();
    script(ME, { status: 401 });
    script(REFRESH, { status: 401 });

    expect(await request(ME, User)).toEqual({ status: RESULT.UNAUTHENTICATED });
    expect(calls).toEqual([ME, REFRESH]);
  });

  it("treats a failing refresh as an error, never a sign-out", async () => {
    const { request, RESULT, FAILURE } = await funnel();
    script(ME, { status: 401 });
    script(REFRESH, { status: 503 });

    const result = await request(ME, User);

    expect(result).toMatchObject({ status: RESULT.ERROR, reason: FAILURE.REFUSED });
    expect(calls).toEqual([ME, REFRESH]);
  });

  it("tells a 404 apart from other refusals", async () => {
    const { request, RESULT, FAILURE } = await funnel();
    script(ME, { status: 404 });
    expect(await request(ME, User)).toMatchObject({ status: RESULT.ERROR, reason: FAILURE.MISSING });
    script(ME, { status: 500 });
    expect(await request(ME, User)).toMatchObject({ status: RESULT.ERROR, reason: FAILURE.REFUSED });
  });

  it("reads a record gone apart from a route the server doesn't have", async () => {
    const { request, isGone, GENERIC_FAILURE } = await funnel();
    // The API's own 404 for a record: its code kept, its words still not user copy.
    script(ME, { status: 404, body: { error: "not_found", detail: "no signal s1" } });
    const gone = await request(ME, User);
    expect(gone).toMatchObject({ code: "not_found", message: GENERIC_FAILURE });
    expect(isGone(gone)).toBe(true);
    // An older API without the route: a bare 404, never "deleted".
    script(ME, { status: 404 });
    expect(isGone(await request(ME, User))).toBe(false);
    // A refusal coded not_found on another status isn't a record gone either.
    script(ME, { status: 400, body: { error: "not_found", detail: "x" } });
    expect(isGone(await request(ME, User))).toBe(false);
  });

  it("says which status the server answered with, its body still kept back", async () => {
    const { request, RESULT, FAILURE, GENERIC_FAILURE } = await funnel();
    script(ME, { status: 502, body: { detail: "an internal detail" } });
    expect(await request(ME, User)).toEqual({
      status: RESULT.ERROR,
      reason: FAILURE.REFUSED,
      httpStatus: 502,
      message: GENERIC_FAILURE,
    });
  });

  it("reports an unreachable refresh as unreachable", async () => {
    const { request, RESULT, FAILURE } = await funnel();
    script(ME, { status: 401 });
    script(REFRESH, "network");

    expect(await request(ME, User)).toMatchObject({ status: RESULT.ERROR, reason: FAILURE.UNREACHABLE });
  });

  it("refreshes at most once: a replay that still 401s is signed out", async () => {
    const { request, RESULT } = await funnel();
    script(ME, { status: 401 }, { status: 401 });
    script(REFRESH, { status: 200 });

    expect(await request(ME, User)).toEqual({ status: RESULT.UNAUTHENTICATED });
    expect(calls).toEqual([ME, REFRESH, ME]);
  });

  it("replays after losing a rotation race (409)", async () => {
    const { request, RESULT } = await funnel();
    script(ME, { status: 401 }, { status: 200, body: { email: "a@example.com" } });
    script(REFRESH, { status: 409 });

    expect(await request(ME, User)).toMatchObject({ status: RESULT.OK });
    expect(calls).toEqual([ME, REFRESH, ME]);
  });

  it("shares one refresh between concurrent 401s", async () => {
    const { request, RESULT } = await funnel();
    script(ME, { status: 401 }, { status: 401 }, { status: 200, body: { email: "a@example.com" } }, {
      status: 200,
      body: { email: "a@example.com" },
    });
    script(REFRESH, { status: 200 });

    const [first, second] = await Promise.all([request(ME, User), request(ME, User)]);

    expect(first.status).toBe(RESULT.OK);
    expect(second.status).toBe(RESULT.OK);
    expect(calls.filter((path) => path === REFRESH)).toHaveLength(1);
  });

  it("never refreshes on the server, where there is no cookie jar to update", async () => {
    vi.stubGlobal("window", undefined);
    const { request, RESULT } = await funnel();
    script(ME, { status: 401 });

    expect(await request(ME, User)).toEqual({ status: RESULT.UNAUTHENTICATED });
    expect(calls).toEqual([ME]);
  });
});

describe("refreshSession", () => {
  it("starts a new refresh once the previous one settled", async () => {
    const { refreshSession, REFRESH: OUTCOME } = await funnel();
    script(REFRESH, { status: 503 }, { status: 200 });

    expect(await refreshSession()).toBe(OUTCOME.FAILED);
    expect(await refreshSession()).toBe(OUTCOME.REFRESHED);
    expect(calls).toEqual([REFRESH, REFRESH]);
  });
});
