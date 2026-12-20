// Watch actions: the URL each one sends.
import { afterEach, beforeEach, describe, expect, expectTypeOf, it, vi } from "vitest";

import type { StepWrite, WatchChange } from "./watches";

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

  it("sends each change to the watch and its steps where the server takes it", async () => {
    const fetchMock = vi.fn(async () => new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);
    const { watchActions } = await import("./watches");
    const sent = () => {
      const [url, init] = fetchMock.mock.calls.at(-1) as unknown as [string, RequestInit];
      return [url, init.method, init.body ? JSON.parse(String(init.body)) : undefined];
    };
    const filter: StepWrite = { kind: "semantic_filter", config: { instructions: "hiring" } };

    await watchActions.create({ name: "Leads", feed_ids: ["f1"], is_active: false, actions: [] });
    expect(sent()).toEqual([
      "http://api.test/v1/watches",
      "POST",
      { name: "Leads", feed_ids: ["f1"], is_active: false, actions: [] },
    ]);
    await watchActions.patch("w1", { name: "Hiring" });
    expect(sent()).toEqual(["http://api.test/v1/watches/w1", "PATCH", { name: "Hiring" }]);
    await watchActions.setActive("w1", false);
    expect(sent()).toEqual(["http://api.test/v1/watches/w1", "PATCH", { is_active: false }]);
    await watchActions.addStep("w1", filter, 1);
    expect(sent()).toEqual(["http://api.test/v1/watches/w1/actions", "POST", { ...filter, rank: 1 }]);
    await watchActions.addStep("w1", filter);
    expect(sent()).toEqual(["http://api.test/v1/watches/w1/actions", "POST", filter]);
    await watchActions.editStep("s1", filter);
    expect(sent()).toEqual(["http://api.test/v1/actions/s1", "PUT", filter]);
    await watchActions.removeStep("s1");
    expect(sent()).toEqual(["http://api.test/v1/actions/s1", "DELETE", undefined]);
    const hook: StepWrite = { kind: "webhook", config: { url: "https://hook.example.com/x", delivery: "instant", method: "POST" } };
    await watchActions.testStep("w1", hook, "s1").catch(() => undefined);
    expect(sent()).toEqual(["http://api.test/v1/watches/w1/actions/test", "POST", { ...hook, id: "s1" }]);
    await watchActions.testStep("w1", hook).catch(() => undefined);
    expect(sent()).toEqual(["http://api.test/v1/watches/w1/actions/test", "POST", { ...hook, id: "" }]);
  });

  it("asks what a step of a kind could take", async () => {
    const answer = { item: [{ field: "title", label: "Title" }], steps: [] };
    const fetchMock = vi.fn(async () => new Response(JSON.stringify(answer), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    const { watchActions } = await import("./watches");

    const result = await watchActions.stepInputs("w1", "log");

    const [url] = fetchMock.mock.calls[0] as unknown as [string];
    expect(url).toBe("http://api.test/v1/watches/w1/inputs?kind=log");
    expect(result.status).toBe("ok");
    if (result.status === "ok") expect(result.data.item?.[0]?.field).toBe("title");
  });

  it("asks what a saved step can take, from the step itself", async () => {
    const answer = { item: [], steps: [] };
    const fetchMock = vi.fn(async () => new Response(JSON.stringify(answer), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    const { watchActions } = await import("./watches");

    const result = await watchActions.savedStepInputs("s1");

    const [url] = fetchMock.mock.calls[0] as unknown as [string];
    expect(url).toBe("http://api.test/v1/actions/s1/inputs");
    expect(result.status).toBe("ok");
  });

  it("takes its request shapes from the contract", () => {
    // A step's kind and its settings must match: a log step has no threshold.
    expectTypeOf({ kind: "log" as const, config: { threshold: 2 } }).not.toMatchTypeOf<StepWrite>();
    expectTypeOf({ kind: "semantic_filter" as const, config: { instructions: "x", threshold: 0.8 } }).toMatchTypeOf<StepWrite>();
    // A change is the contract's WatchChangeInput: only its three fields.
    expectTypeOf({ name: "Hiring" }).toMatchTypeOf<WatchChange>();
    expectTypeOf({ actions: [] }).not.toMatchTypeOf<WatchChange>();
  });
});
