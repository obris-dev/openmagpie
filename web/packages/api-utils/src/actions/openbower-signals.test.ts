// Saved signal actions: the URL, method and body each one sends.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const WIRE = {
  id: "s1",
  name: "Hiring leads",
  external_id: "01SIGNAL",
  webhook_url: "https://api.openbower.example.com/***",
  columns: [{ key: "c_company", label: "Company", type: "text" }],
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

function answering(body: unknown) {
  const fetchMock = vi.fn<(url: string, init?: RequestInit) => Promise<Response>>(
    async () => new Response(JSON.stringify(body), { status: 200 }),
  );
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

describe("openbowerSignalActions", () => {
  it("lists a page after a cursor and reads one by its id", async () => {
    const fetchMock = answering({ items: [WIRE], next_cursor: null });
    const { openbowerSignalActions } = await import("./openbower-signals");
    const page = await openbowerSignalActions.list("s0");
    expect(page.status).toBe("ok");
    expect(fetchMock.mock.calls[0]![0]).toContain("/v1/openbower/signals?");
    expect(fetchMock.mock.calls[0]![0]).toContain("after=s0");
    answering(WIRE);
    const one = await openbowerSignalActions.get("s1");
    expect(one.status === "ok" && one.data.name).toBe("Hiring leads");
  });

  it("imports with a POST of its name and webhook URL", async () => {
    const fetchMock = answering({ ...WIRE, dry_run: false });
    const { openbowerSignalActions } = await import("./openbower-signals");
    const body = {
      name: "Hiring leads",
      webhook_url: "https://api.openbower.example.com/v1/signals/01SIGNAL/ingest/t",
    };
    await openbowerSignalActions.importSignal(body);
    expect(fetchMock.mock.calls[0]![0]).toBe("http://api.test/v1/openbower/signals/import");
    expect(JSON.parse(String(fetchMock.mock.calls[0]![1]!.body))).toEqual(body);
  });

  it("creates with a POST of its name and columns to the collection", async () => {
    const fetchMock = answering({ ...WIRE, dry_run: false });
    const { openbowerSignalActions } = await import("./openbower-signals");
    const body = { name: "Hiring leads", columns: [{ label: "Company", type: "text" as const }] };
    await openbowerSignalActions.create(body);
    expect(fetchMock.mock.calls[0]![0]).toBe("http://api.test/v1/openbower/signals");
    expect(fetchMock.mock.calls[0]![1]!.method).toBe("POST");
    expect(JSON.parse(String(fetchMock.mock.calls[0]![1]!.body))).toEqual(body);
  });

  it("edits with a PATCH of only what changes, refreshes with a POST, deletes with a DELETE", async () => {
    const fetchMock = answering({ ...WIRE, dry_run: false });
    const { openbowerSignalActions } = await import("./openbower-signals");
    await openbowerSignalActions.update("s1", { name: "Renamed" });
    await openbowerSignalActions.refresh("s1");
    await openbowerSignalActions.remove("s1");
    expect(fetchMock.mock.calls.map(([url, init]) => `${init?.method} ${url}`)).toEqual([
      "PATCH http://api.test/v1/openbower/signals/s1",
      "POST http://api.test/v1/openbower/signals/s1/refresh",
      "DELETE http://api.test/v1/openbower/signals/s1",
    ]);
    expect(JSON.parse(String(fetchMock.mock.calls[0]![1]!.body))).toEqual({
      name: "Renamed",
    });
  });

  it("reads the watches that use one, the rest a page at a time", async () => {
    const fetchMock = answering({ watch_count: 0, watches: [] });
    const { openbowerSignalActions } = await import("./openbower-signals");
    await openbowerSignalActions.usedBy("s1");
    await openbowerSignalActions.usedBy("s1", "w9");
    expect(fetchMock.mock.calls.map(([url]) => url)).toEqual([
      "http://api.test/v1/openbower/signals/s1/used-by",
      "http://api.test/v1/openbower/signals/s1/used-by?limit=100&after=w9",
    ]);
  });
});
