// Saved-webhook actions: the URL, method and body each one sends.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const WIRE = { id: "w1", name: "Hiring alerts", url: "https://hooks.example.com/***", method: "POST", user_id: "u1" };

beforeEach(() => {
  vi.stubEnv("NEXT_PUBLIC_API_URL", "http://api.test");
  vi.stubGlobal("window", {});
  vi.stubGlobal("navigator", {});
});

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
});

describe("webhookActions", () => {
  it("edits with a PUT of its name and target, and tests with a POST", async () => {
    const fetchMock = vi.fn(async (_url: string, init?: RequestInit) =>
      new Response(
        JSON.stringify(init?.method === "POST" ? { ok: true, http_status: 200, duration_ms: 12 } : { ...WIRE, dry_run: false }),
        { status: 200 },
      ),
    );
    vi.stubGlobal("fetch", fetchMock);
    const { webhookActions } = await import("./webhooks");
    const body = { name: "Hiring alerts", url: WIRE.url, method: "POST" as const, auth: { kind: "bearer" as const, token: "***" } };
    await webhookActions.update("w1", body);
    const [url, init] = fetchMock.mock.calls[0]!;
    expect(url).toBe("http://api.test/v1/webhooks/w1");
    expect(init?.method).toBe("PUT");
    expect(JSON.parse(String(init?.body))).toEqual(body);
    const tested = await webhookActions.test({ ...body, webhook_id: "w1" });
    expect(fetchMock.mock.calls[1]![0]).toBe("http://api.test/v1/webhooks/test");
    expect(tested).toMatchObject({ data: { ok: true, http_status: 200 } });
  });

  it("reads the watches that use one", async () => {
    const fetchMock = vi.fn<(url: string) => Promise<Response>>(
      async () => new Response(JSON.stringify({ watch_count: 0, watches: [] }), { status: 200 }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const { webhookActions } = await import("./webhooks");
    await webhookActions.usedBy("w1");
    expect(fetchMock.mock.calls[0]![0]).toBe("http://api.test/v1/webhooks/w1/used-by");
    // The rest, a page at a time from a cursor, at the server's largest page.
    await webhookActions.usedBy("w1", "w9");
    expect(fetchMock.mock.calls[1]![0]).toBe("http://api.test/v1/webhooks/w1/used-by?limit=100&after=w9");
  });
});
