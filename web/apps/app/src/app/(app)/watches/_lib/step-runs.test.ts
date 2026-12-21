import { afterEach, describe, expect, it, vi } from "vitest";

import { WatchActionRunStateSchema, type PluginRunWire, type WatchActionRunState } from "@magpie/schema";

import { OUTCOME, bindChain, bindStep, shownOutcome, type StepWire } from "./steps";

const RUN = WatchActionRunStateSchema.enum;

/** A step as the API sends it. */
function step(kind: string, config: Record<string, unknown>, detail = ""): StepWire {
  return { id: "s1", kind, rank: 0, config, created_at: null, summary: { detail }, resource_name: null };
}

/** A run of that step, finished unless `queued`. Typed as the wire's plugin
 * member (any kind, an untyped result), so a result off its kind's contract
 * can still be built, and a renamed field fails the type check. */
function run(
  state: WatchActionRunState,
  {
    result = null,
    error = "",
    queued = false,
    scheduled = null,
  }: { result?: Record<string, unknown> | null; error?: string; queued?: boolean; scheduled?: string | null } = {},
): PluginRunWire {
  return {
    id: "r1",
    watch_id: "w1",
    action_id: "s1",
    feed_item_id: "i1",
    kind: "semantic_filter",
    state,
    error,
    result,
    scheduled_at: scheduled,
    started_at: null,
    completed_at: queued ? null : "2026-12-08T01:00:00Z",
    created_at: null,
  };
}

const FILTER = step("semantic_filter", { instructions: "Posts asking for help", threshold: 0.8, fetch_external_content: true });
const EXTRACT = step("extract", {
  fields: [
    { name: "service", description: "the service" },
    { name: "urgency", description: "how urgent" },
  ],
  fetch_external_content: false,
});
const LOG = step("log", { prefix: "[q]", delivery: "instant", fields: { title: "title", url: "url" } });
const DIGEST = step("webhook", { url: "https://hooks.example.com/***", method: "POST", delivery: "digest", digest_interval_seconds: 3600 });
const BOWER = step("bower", { url: "https://bower.example.com/***", delivery: "instant", columns: { c_title: "title", c_url: "url" } });
const PLUGIN = step("slack_post", {}, "posts to #x");

afterEach(() => vi.restoreAllMocks());

describe("bindStep settings", () => {
  it("lists a filter's settings", () => {
    expect(bindStep(FILTER).settings).toEqual([
      { label: "Looks for", value: "Posts asking for help" },
      { label: "Passes at", value: "0.80" },
      { label: "Reads linked articles", value: "Yes" },
      { label: "Model", value: "Server default" },
    ]);
  });

  it("lists extract's fields", () => {
    expect(bindStep(EXTRACT).settings).toEqual([
      {
        label: "Fields",
        list: [
          { name: "service", detail: "the service" },
          { name: "urgency", detail: "how urgent" },
        ],
      },
      { label: "Reads linked articles", value: "No" },
      { label: "Model", value: "Server default" },
    ]);
  });

  it("adds extract's instructions when it has some", () => {
    const withInstructions = step("extract", {
      fields: [{ name: "service", description: "the service" }],
      instructions: " Only the self-hosted one ",
    });
    expect(bindStep(withInstructions).settings).toContainEqual({ label: "Instructions", value: "Only the self-hosted one" });
    expect(bindStep(EXTRACT).settings.map((setting) => setting.label)).not.toContain("Instructions");
  });

  it("lists a log's prefix, cadence and fields", () => {
    expect(bindStep(LOG).settings).toEqual([
      { label: "Prefix", value: "[q]" },
      { label: "Delivery", value: "As each post comes" },
      { label: "Logs", chips: ["title", "url"] },
    ]);
  });

  it("lists a delivery's target, cadence and what it sends", () => {
    expect(bindStep(DIGEST).settings).toEqual([
      { label: "Target", value: "POST https://hooks.example.com/***" },
      { label: "Delivery", value: "Every 1 h" },
      { label: "Sends", value: "The whole post" },
    ]);
    const signed = { ...DIGEST, config: { ...DIGEST.config, auth: { kind: "basic", username: "ops", password: "***" } } };
    expect(bindStep(signed).settings[1]).toEqual({ label: "Authentication", value: "Basic auth" });
  });

  it("lists OpenBower's target and each column with the field that fills it", () => {
    expect(bindStep(BOWER).settings).toEqual([
      { label: "Target", value: "https://bower.example.com/***" },
      { label: "Delivery", value: "As each post comes" },
      {
        label: "Columns",
        list: [
          { name: "c_title", detail: "From title" },
          { name: "c_url", detail: "From url" },
        ],
      },
    ]);
  });

  it("falls back to the server's summary for a plugin's step", () => {
    expect(bindStep(PLUGIN).settings).toEqual([{ label: "Does", value: "posts to #x" }]);
  });
});

describe("bindStep note", () => {
  it("gives a judged run's score and reason", () => {
    const result = { passed: true, score: 0.912, reason: "Asks for a lighter alternative", enrichment_status: "included" };
    expect(bindStep(FILTER).note(run(RUN.succeeded, { result }))).toBe("0.91 | Asks for a lighter alternative");
    const gated = { passed: false, score: 0.1, reason: "", enrichment_status: "disabled" };
    expect(bindStep(FILTER).note(run(RUN.gated, { result: gated }))).toBe("0.10");
  });

  it("gives what extract found for each field it looked for, in the step's order", () => {
    // `other` is a field the step had when this run looked for it.
    const result = { extracted: { urgency: "high", service: "Nextcloud", other: "x" }, status: "partial", enrichment_status: "disabled" };
    expect(bindStep(EXTRACT).note(run(RUN.succeeded, { result }))).toEqual({
      values: [
        { name: "service", value: "Nextcloud" },
        { name: "urgency", value: "high" },
        { name: "other", value: "x" },
      ],
    });
    // The engine returns every field asked for, "" for one it couldn't fill.
    const partial = { extracted: { service: "", urgency: "low" }, status: "partial", enrichment_status: "disabled" };
    expect(bindStep(EXTRACT).note(run(RUN.succeeded, { result: partial }))).toEqual({
      values: [
        { name: "service", value: null },
        { name: "urgency", value: "low" },
      ],
    });
    const none = { extracted: {}, status: "empty", enrichment_status: "disabled" };
    expect(bindStep(EXTRACT).note(run(RUN.succeeded, { result: none }))).toBe("Found none of its fields");
  });

  it("gives a delivery's HTTP status, and what OpenBower said", () => {
    expect(bindStep(DIGEST).note(run(RUN.succeeded, { result: { http_status: 200 } }))).toBe("HTTP 200");
    expect(bindStep(BOWER).note(run(RUN.succeeded, { result: { http_status: 200, accepted: 3 } }))).toBe("HTTP 200 | 3 accepted");
    expect(bindStep(BOWER).note(run(RUN.succeeded, { result: { http_status: 207, accepted: null, error: "bad_column" } }))).toBe(
      "HTTP 207 | bad_column",
    );
    expect(bindStep(LOG).note(run(RUN.succeeded, { result: { rendered: "[q] x" } }))).toBe("");
  });

  it("says where a running or failed run stands, and nothing its status already says", () => {
    expect(bindStep(FILTER).note(run(RUN.pending, { queued: true }))).toBe("");
    expect(bindStep(DIGEST).note(run(RUN.pending, { queued: true }))).toBe("");
    expect(bindStep(FILTER).note(run(RUN.running, { queued: true }))).toBe("Running now");
    expect(bindStep(FILTER).note(run(RUN.failed, { queued: true, error: "Engine timed out" }))).toBe("Retrying: Engine timed out");
    expect(bindStep(FILTER).note(run(RUN.errored, { error: "The post can't be read" }))).toBe("The post can't be read");
    expect(bindStep(FILTER).note(run(RUN.skipped))).toBe("");
  });

  it("says when a digest goes out, and when a retry comes", () => {
    const closes = "2026-12-08T15:40:00Z"; // a queued digest run is scheduled for its window's close
    expect(bindStep(DIGEST).note(run(RUN.pending, { queued: true, scheduled: closes }))).toEqual({ lead: "Sending", at: closes });
    expect(bindStep(FILTER).note(run(RUN.pending, { queued: true, scheduled: closes }))).toBe(""); // not a digest
    const backoff = "2026-12-08T15:04:00Z";
    expect(bindStep(FILTER).note(run(RUN.failed, { queued: true, error: "Engine timed out", scheduled: backoff }))).toEqual({
      lead: "Retrying",
      at: backoff,
      rest: "Engine timed out",
    });
    expect(bindStep(FILTER).note(run(RUN.failed, { queued: true, scheduled: backoff }))).toEqual({ lead: "Retrying", at: backoff });
  });

  it("gives a waiting run of a paused watch no send or retry time, only a failure's cause", () => {
    // The page says once that the watch is paused; its rows don't repeat it.
    const paused = { watchPaused: true };
    const closes = "2026-12-08T15:40:00Z";
    expect(bindStep(FILTER, paused).note(run(RUN.pending, { queued: true }))).toBe("");
    expect(bindStep(DIGEST, paused).note(run(RUN.pending, { queued: true, scheduled: closes }))).toBe(""); // not "Sending in"
    expect(bindStep(FILTER, paused).note(run(RUN.failed, { queued: true, error: "Engine timed out", scheduled: closes }))).toBe(
      "Engine timed out", // not "Retrying in"
    );
    expect(bindChain([FILTER, DIGEST], paused)[1]!.bound.note(run(RUN.pending, { queued: true, scheduled: closes }))).toBe("");
    expect(bindStep(FILTER, paused).note(run(RUN.running, { queued: true }))).toBe(""); // held with the rest
    expect(bindStep(FILTER, paused).note(run(RUN.pending, { queued: true, error: "stale" }))).toBe(""); // not a failure's cause
    expect(bindStep(FILTER, paused).note(run(RUN.failed, { queued: true, scheduled: closes }))).toBe(""); // no cause stored
    expect(bindStep(FILTER, paused).note(run(RUN.errored, { error: "gone" }))).toBe("gone"); // finished runs are unchanged
  });

  it("gives a plugin's step only the state notes", () => {
    expect(bindStep(PLUGIN).note(run(RUN.pending, { queued: true }))).toBe("");
    expect(bindStep(PLUGIN).note(run(RUN.errored, { error: "Slack said no" }))).toBe("Slack said no");
    expect(bindStep(PLUGIN).note(run(RUN.succeeded, { result: { ts: "1.2" } }))).toBe("");
  });

  it("reports a result off its contract and shows no note", () => {
    const error = vi.spyOn(console, "error").mockImplementation(() => {});
    expect(bindStep(FILTER).note(run(RUN.succeeded, { result: { score: "high" } }))).toBe("");
    expect(error).toHaveBeenCalledWith("contract mismatch in a semantic_filter step's result:", expect.anything());
  });

  it("blames the config, not the result, when the step's config is off its contract", () => {
    const error = vi.spyOn(console, "error").mockImplementation(() => {});
    const broken = step("semantic_filter", { threshold: "high" });
    const result = { passed: true, score: 0.9, reason: "x", enrichment_status: "disabled" };
    expect(bindStep(broken).note(run(RUN.succeeded, { result }))).toBe("");
    expect(error).toHaveBeenCalledWith("contract mismatch in a semantic_filter step's config:", expect.anything());
  });

  it("reads a step's config once, however many runs it describes", () => {
    const error = vi.spyOn(console, "error").mockImplementation(() => {});
    const bound = bindStep(step("semantic_filter", { threshold: "high" }));
    const result = { passed: true, score: 0.9, reason: "x", enrichment_status: "disabled" };
    for (let n = 0; n < 3; n += 1) bound.note(run(RUN.succeeded, { result }));
    expect(error).toHaveBeenCalledTimes(1); // at bind, not per run
  });
});

describe("bindStep decision", () => {
  it("gives a filter's score against the bar the run was judged by, the article read and why", () => {
    const result = {
      passed: true,
      score: 0.912,
      reason: " Asks for a lighter alternative ",
      enrichment_status: "included",
      threshold: 0.75, // the run's own bar, not the step's 0.80 today
    };
    expect(bindStep(FILTER).decision(run(RUN.succeeded, { result }))).toEqual({
      facts: [
        { label: "Confidence", value: "0.91 (passes at 0.75)" },
        { label: "Linked article", value: "Read" },
      ],
      reason: "Asks for a lighter alternative",
    });
  });

  it("gives every extract field, found or not, and how many it found", () => {
    const result = { extracted: { service: "", urgency: "high" }, status: "partial", enrichment_status: "unavailable" };
    expect(bindStep(EXTRACT).decision(run(RUN.succeeded, { result }))).toEqual({
      facts: [
        { label: "Found", value: "1 of 2" },
        { label: "Linked article", value: "Could not be read" },
      ],
      values: [
        { name: "service", value: null },
        { name: "urgency", value: "high" },
      ],
    });
  });

  it("leaves out the linked article when there was none to read or reading is off", () => {
    for (const enrichment_status of ["not_applicable", "disabled"]) {
      const result = { passed: true, score: 0.9, reason: "", enrichment_status };
      expect(bindStep(FILTER).decision(run(RUN.succeeded, { result }))?.facts).toEqual([
        { label: "Confidence", value: "0.90" }, // an older run: no bar stored, its score alone
      ]);
    }
  });

  it("says how many fields extract found: all, none, or yes / no for one field", () => {
    const found = (fields: string[], extracted: Record<string, string>) =>
      bindStep(step("extract", { fields: fields.map((name) => ({ name, description: `the ${name}` })) })).decision(
        run(RUN.succeeded, { result: { extracted, status: "partial", enrichment_status: "not_applicable" } }),
      )?.facts[0]?.value;
    expect(found(["a", "b"], { a: "1", b: "2" })).toBe("All 2");
    expect(found(["a", "b"], { a: "", b: "" })).toBe("None");
    expect(found(["a"], { a: "1" })).toBe("Yes");
    expect(found(["a"], { a: "" })).toBe("No");
  });

  it("leaves a delivery's status to the delivery, keeping what OpenBower said", () => {
    expect(bindStep(DIGEST).decision(run(RUN.succeeded, { result: { http_status: 200 } }))?.facts).toEqual([]);
    const refused = { http_status: 207, accepted: 0, error: "bad_column", detail: "c_x is not a column" };
    expect(bindStep(BOWER).decision(run(RUN.succeeded, { result: refused }))?.facts).toEqual([
      { label: "Accepted", value: "0" },
      { label: "OpenBower said", value: "bad_column: c_x is not a column" },
    ]);
    expect(bindStep(LOG).decision(run(RUN.succeeded, { result: { rendered: "[q] A post" } }))).toEqual({
      facts: [],
      lines: [{ label: "Wrote", value: "[q] A post" }], // its own line, not a grid cell
    });
  });

  it("names the model a filter or extract run used, when it was recorded", () => {
    const judged = { passed: true, score: 0.9, reason: "", enrichment_status: "not_applicable", threshold: 0.8, model: "gpt-x" };
    expect(bindStep(FILTER).decision(run(RUN.succeeded, { result: judged }))?.facts).toContainEqual({ label: "Model", value: "gpt-x" });
    const read = { extracted: { service: "x", urgency: "" }, status: "partial", enrichment_status: "not_applicable", model: "gpt-x" };
    expect(bindStep(EXTRACT).decision(run(RUN.succeeded, { result: read }))?.facts).toContainEqual({ label: "Model", value: "gpt-x" });
  });

  it("doesn't take a field named like an Object built-in as found", () => {
    const step = { ...EXTRACT, config: { ...EXTRACT.config, fields: [{ name: "constructor", description: "d" }, { name: "service", description: "d" }] } };
    const older = { extracted: { service: "x" }, status: "complete", enrichment_status: "not_applicable" };
    const bound = bindStep(step);
    expect(() => bound.note(run(RUN.succeeded, { result: older }))).not.toThrow();
    expect(bound.decision(run(RUN.succeeded, { result: older }))?.values).toEqual([{ name: "service", value: "x" }]);
  });

  it("reads an empty value as not found, as the server counts it", () => {
    const result = { extracted: { service: "x", urgency: "  " }, status: "partial", enrichment_status: "not_applicable" };
    const decision = bindStep(EXTRACT).decision(run(RUN.succeeded, { result }));
    expect(decision?.values).toEqual([
      { name: "service", value: "x" },
      { name: "urgency", value: null },
    ]);
    expect(decision?.facts[0]).toEqual({ label: "Found", value: "1 of 2" });
  });

  it("lists the fields an extract run looked for (its own keys), in the step's order", () => {
    // The step today has service and urgency; this run looked for budget (since
    // removed) and service, and never for urgency (added after it ran).
    const result = { extracted: { budget: "", service: "x" }, status: "partial", enrichment_status: "not_applicable" };
    const expected = [
      { name: "service", value: "x" }, // the step's order first
      { name: "budget", value: null }, // then one the step no longer has
    ];
    expect(bindStep(EXTRACT).decision(run(RUN.succeeded, { result }))?.values).toEqual(expected);
    expect(bindStep(EXTRACT).note(run(RUN.succeeded, { result }))).toEqual({ values: expected }); // the row agrees
  });

  it("gives a plugin's result as it came", () => {
    expect(bindStep(PLUGIN).decision(run(RUN.succeeded, { result: { ts: "1.2", ok: true } }))).toEqual({
      facts: [
        { label: "ts", value: "1.2" },
        { label: "ok", value: "true" },
      ],
    });
  });

  it("gives a failure's error as its reason", () => {
    expect(bindStep(FILTER).decision(run(RUN.errored, { error: " The post can't be read " }))).toEqual({
      facts: [],
      reason: "The post can't be read",
    });
    expect(bindStep(FILTER).decision(run(RUN.failed, { error: "" }))).toBeNull();
  });

  it("has none for a run not finished or skipped", () => {
    expect(bindStep(FILTER).decision(run(RUN.pending, { queued: true }))).toBeNull();
    expect(bindStep(FILTER).decision(run(RUN.failed, { queued: true, error: "x" }))).toBeNull(); // retrying
    expect(bindStep(FILTER).decision(run(RUN.skipped))).toBeNull();
  });
});

describe("bindStep outcome", () => {
  it("files a run under its kind's outcome, by state and half", () => {
    expect(bindStep(FILTER).outcome(run(RUN.succeeded))?.label).toBe("passed");
    expect(bindStep(FILTER).outcome(run(RUN.gated))?.key).toBe(OUTCOME.GATED);
    expect(bindStep(FILTER).outcome(run(RUN.failed))?.key).toBe(OUTCOME.FAILED); // gave up
    expect(bindStep(FILTER).outcome(run(RUN.failed, { queued: true }))?.key).toBe(OUTCOME.WAITING); // still retrying
    expect(bindStep(DIGEST).outcome(run(RUN.succeeded))?.label).toBe("delivered");
    // OpenBower is a step that sends to a receiver too: the same word.
    expect(bindStep(BOWER).outcome(run(RUN.succeeded))?.label).toBe("delivered");
    expect(bindStep(PLUGIN).outcome(run(RUN.succeeded))?.label).toBe("succeeded");
  });

  it("reports a run no outcome counts", () => {
    const error = vi.spyOn(console, "error").mockImplementation(() => {});
    // A succeeded run with no completion time: in no outcome's half.
    expect(bindStep(FILTER).outcome(run(RUN.succeeded, { queued: true }))).toBeNull();
    expect(error).toHaveBeenCalledWith("run state no outcome counts:", RUN.succeeded, "unfinished");
  });

  it("reads Paused for anything unfinished on a paused watch, and only then", () => {
    const active = bindStep(FILTER);
    const paused = bindChain([FILTER], { watchPaused: true })[0]!.bound;
    expect(active.status(run(RUN.running, { queued: true }))?.label).toBe("Waiting");
    expect(paused.status(run(RUN.running, { queued: true }))?.label).toBe("Paused");
    expect(paused.status(run(RUN.succeeded))?.label).toBe("Passed"); // finished runs keep theirs
    // The same word for a step's counts, its tabs and an empty tab: only the waiting outcome.
    const held = { watchPaused: true };
    expect(shownOutcome({ key: OUTCOME.WAITING, label: "waiting" }, held).label).toBe("paused");
    expect(shownOutcome({ key: OUTCOME.WAITING, label: "waiting" }, {}).label).toBe("waiting");
    expect(shownOutcome({ key: OUTCOME.FAILED, label: "failed" }, held).label).toBe("failed");
    expect(shownOutcome({ key: null, label: "Processed" }, held).label).toBe("Processed"); // All
  });
});
