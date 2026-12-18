// Connection actions: the URL, method and body each one sends.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const WIRE = { id: "c1", kind: "openbower", settings: { server_url: "https://openbower.example.com", api_key: "***" }, user_id: "u1" };

beforeEach(() => {
  vi.stubEnv("NEXT_PUBLIC_API_URL", "http://api.test");
  vi.stubGlobal("window", {});
  vi.stubGlobal("navigator", {});
});

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
});

describe("connectionActions", () => {
  it("reads the account's one connection of a kind", async () => {
    const fetchMock = vi.fn<(url: string) => Promise<Response>>(
      async () => new Response(JSON.stringify({ items: [WIRE], next_cursor: null }), { status: 200 }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const { connectionActions } = await import("./connections");
    const res = await connectionActions.list("openbower");
    expect(fetchMock.mock.calls[0]![0]).toBe("http://api.test/v1/connections?limit=1&kind=openbower");
    expect(res).toMatchObject({ data: { items: [{ id: "c1" }] } });
  });

  it("edits with a PUT of its kind and settings, and checks with a POST", async () => {
    const fetchMock = vi.fn<(url: string, init?: RequestInit) => Promise<Response>>(async (url) =>
      new Response(
        JSON.stringify(url.endsWith("/check") ? { ok: true, duration_ms: 90 } : { ...WIRE, dry_run: false }),
        { status: 200 },
      ),
    );
    vi.stubGlobal("fetch", fetchMock);
    const { connectionActions } = await import("./connections");
    const body = { kind: "openbower" as const, settings: { server_url: WIRE.settings.server_url, api_key: "***" } };
    await connectionActions.update("c1", body);
    const [url, init] = fetchMock.mock.calls[0]!;
    expect(url).toBe("http://api.test/v1/connections/c1");
    expect(init?.method).toBe("PUT");
    expect(JSON.parse(String(init?.body))).toEqual(body);
    const checked = await connectionActions.check({ ...body, connection_id: "c1" });
    expect(fetchMock.mock.calls[1]![0]).toBe("http://api.test/v1/connections/check");
    expect(JSON.parse(String(fetchMock.mock.calls[1]![1]?.body))).toEqual({ ...body, connection_id: "c1" });
    expect(checked).toMatchObject({ data: { ok: true, duration_ms: 90 } });
  });
});
