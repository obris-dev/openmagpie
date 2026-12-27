// Watch actions: the URL each one sends.
import { afterEach, beforeEach, describe, expect, expectTypeOf, it, vi } from "vitest";

import type { BowerConnectNewWrite, StepWrite, WatchChange } from "./watches";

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

  it("reads a start's answer with no backfill_id as null: its earlier posts weren't queued", async () => {
    const watch = { ...PAGE.items[0], is_active: true };
    const fetchMock = vi.fn(async () => new Response(JSON.stringify(watch), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    const { watchActions } = await import("./watches");

    const result = await watchActions.start("w1", "2h");

    expect(result.status === "ok" && result.data.backfill_id).toBeNull();
  });

  it("reads one watch with its steps", async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify({}), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    const { watchActions } = await import("./watches");

    await watchActions.get("w1");

    const [url] = fetchMock.mock.calls[0] as unknown as [string];
    expect(url).toBe("http://api.test/v1/watches/w1");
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
    await watchActions.start("w1", "2h");
    expect(sent()).toEqual(["http://api.test/v1/watches/w1", "PATCH", { is_active: true, occurred_since: "2h" }]);
    await watchActions.start("w1", null);
    expect(sent()).toEqual(["http://api.test/v1/watches/w1", "PATCH", { is_active: true }]);
    await watchActions.addStep("w1", filter, 1);
    expect(sent()).toEqual(["http://api.test/v1/watches/w1/actions", "POST", { ...filter, rank: 1 }]);
    await watchActions.addStep("w1", filter);
    expect(sent()).toEqual(["http://api.test/v1/watches/w1/actions", "POST", filter]);
    await watchActions.editStep("s1", filter);
    expect(sent()).toEqual(["http://api.test/v1/actions/s1", "PUT", filter]);
    await watchActions.removeStep("s1");
    expect(sent()).toEqual(["http://api.test/v1/actions/s1", "DELETE", undefined]);
    await watchActions.moveStep("s1", 0, 2).catch(() => undefined);
    expect(sent()).toEqual(["http://api.test/v1/actions/s1/move", "POST", { rank: 0, from_rank: 2 }]);
    const hook: StepWrite = { kind: "webhook", config: { url: "https://hook.example.com/x", delivery: "instant", method: "POST" } };
    await watchActions.testStep("w1", hook, "s1").catch(() => undefined);
    expect(sent()).toEqual(["http://api.test/v1/watches/w1/actions/test", "POST", { ...hook, id: "s1" }]);
    await watchActions.testStep("w1", hook).catch(() => undefined);
    expect(sent()).toEqual(["http://api.test/v1/watches/w1/actions/test", "POST", { ...hook, id: "" }]);
  });

  it("makes a new signal from an OpenBower step, or a dry run of it", async () => {
    const made = { dry_run: false, signal_id: "sg1", signal_name: "Leads", columns: [] };
    const fetchMock = vi.fn(async () => new Response(JSON.stringify(made), { status: 201 }));
    vi.stubGlobal("fetch", fetchMock);
    const { watchActions } = await import("./watches");
    const sent = () => {
      const [url, init] = fetchMock.mock.calls.at(-1) as unknown as [string, RequestInit];
      return [url, init.method, JSON.parse(String(init.body))];
    };
    const signal: BowerConnectNewWrite = {
      new_signal: true,
      name: "Leads",
      columns: [{ label: "Role", source: "title" }],
      delivery: "instant",
      rank: 2,
    };

    const result = await watchActions.connectBower("w1", signal);
    expect(sent()).toEqual(["http://api.test/v1/watches/w1/connect-bower", "POST", signal]);
    expect(result.status === "ok" && result.data.signal_id).toBe("sg1");
    const starting: BowerConnectNewWrite = { new_signal: true, step_id: "s1", delivery: "digest", digest_interval_seconds: 3600 };
    await watchActions.connectBower("w1", starting, { dryRun: true });
    expect(sent()).toEqual(["http://api.test/v1/watches/w1/connect-bower?dry_run=true", "POST", starting]);
  });

  it("reads a dry run's starting columns, and a signal saved without its step", async () => {
    const dryRun = {
      dry_run: true,
      external_id: null,
      signal_id: null,
      action: null,
      signal_name: "Leads 2",
      columns: [{ key: "", label: "Title", type: "text", field: "title", source: "title" }],
      unmatched_fields: [],
      left_out_fields: [],
    };
    const notSaved = { error: "step_not_saved", detail: "Saved, the step not.", signal_id: "sg1", signal_name: "Leads", column_map: { f_title: "title" } };
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(new Response(JSON.stringify(dryRun), { status: 200 }))
      .mockResolvedValueOnce(new Response(JSON.stringify(notSaved), { status: 409 }));
    vi.stubGlobal("fetch", fetchMock);
    const { watchActions } = await import("./watches");
    const starting: BowerConnectNewWrite = { new_signal: true, delivery: "instant" };

    const read = await watchActions.connectBower("w1", starting, { dryRun: true });
    expect(read.status === "ok" && read.data).toMatchObject({ dry_run: true, signal_name: "Leads 2", columns: [{ label: "Title", source: "title" }] });
    const saved = await watchActions.connectBower("w1", { ...starting, name: "Leads", columns: [{ label: "Title", source: "title" }] });
    expect(saved).toMatchObject({ status: "error", httpStatus: 409, code: "step_not_saved", body: { signal_id: "sg1", column_map: { f_title: "title" } } });
  });

  it("asks what a step of a kind could take", async () => {
    const answer = { item: [{ field: "title", label: "Title" }], steps: [] };
    const fetchMock = vi.fn(async () => new Response(JSON.stringify(answer), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    const { watchActions } = await import("./watches");

    const result = await watchActions.stepInputs("w1", "log");

    const [url] = fetchMock.mock.calls[0] as unknown as [string];
    expect(url).toBe("http://api.test/v1/watches/w1/fields?kind=log");
    // Going in at a place: only the steps above it are listed.
    await watchActions.stepInputs("w1", "log", 2);
    const [placed] = fetchMock.mock.calls[1] as unknown as [string];
    expect(placed).toBe("http://api.test/v1/watches/w1/fields?kind=log&rank=2");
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
    expect(url).toBe("http://api.test/v1/actions/s1/fields");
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
