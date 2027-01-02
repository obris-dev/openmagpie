import { describe, expect, it, vi } from "vitest";

import { WatchActionKindSchema, WatchActionRunStateSchema } from "@magpie/schema";

import {
  OUTCOME,
  countOutcomes,
  bindChain,
  stepName,
  bindStep,
  isOutcomeKey,
  outcomeFilter,
  outcomeTabs,
  stepOutcome,
  stepOutcomes,
  unclaimedStates,
  waitingOf,
  type StepWire,
} from "./steps";
import { inputSource, sentKeys } from "./steps/delivery";

/** A step as the API sends it; any kind fits the wire's plugin member, so no
 * cast is needed. */
function step(kind: string, config: Record<string, unknown>, detail = ""): StepWire {
  return { id: "s1", kind, rank: 0, config, created_at: null, summary: { detail }, resource_name: null };
}

/** What a step's row shows (the bound step's display). */
function showStep(wire: StepWire) {
  return bindStep(wire).display;
}

describe("bindStep display", () => {
  it("shows a filter's threshold and criteria, and reading linked articles only when it's off", () => {
    const config = { instructions: "Posts asking for help", threshold: 0.8, fetch_external_content: true };
    expect(showStep(step("semantic_filter", config))).toEqual({
      label: "Filter",
      facts: ["Passes at 0.80"],
      body: { kind: "quote", text: "Posts asking for help" },
    });
    expect(showStep(step("semantic_filter", { ...config, fetch_external_content: false })).facts).toEqual([
      "Passes at 0.80",
      "Skips linked articles",
    ]);
  });

  it("names a filter's model only when one is pinned", () => {
    const shown = showStep(
      step("semantic_filter", {
        instructions: "x",
        threshold: 0.5,
        fetch_external_content: false,
        engine: { kind: "", model: "gpt-4o-mini" },
      }),
    );
    expect(shown.facts).toEqual(["Passes at 0.50", "Skips linked articles", "Model gpt-4o-mini"]);
  });

  it("shows extract's fields as chips", () => {
    const shown = showStep(
      step("extract", {
        fields: [
          { name: "service", description: "the service" },
          { name: "urgency", description: "how urgent" },
        ],
        fetch_external_content: false,
      }),
    );
    expect(shown.facts).toEqual(["2 fields", "Skips linked articles"]);
    expect(shown.body).toEqual({ kind: "chips", items: ["service", "urgency"] });
  });

  it("names the saved webhook a webhook step sends to, where its own URL would be", () => {
    const pointer = { webhook_id: "wh1", url: null, method: "POST", delivery: "instant", fields: {} };
    const named = { ...step("webhook", pointer), resource_name: "Hiring alerts" };
    expect(showStep(named)).toMatchObject({ facts: ["To Hiring alerts", "As each post comes", "Sends the whole post"], body: { kind: "none" } });
    expect(bindStep(named).settings[0]).toEqual({ label: "Target", value: "To Hiring alerts" });
    // Its name not read (the webhook gone): still said where it goes.
    expect(showStep(step("webhook", pointer)).facts[0]).toBe("To a saved webhook");
  });

  it("shows a webhook's cadence, what it sends and its masked target", () => {
    const shown = showStep(
      step("webhook", {
        url: "https://hooks.example.com/***",
        method: "POST",
        delivery: "digest",
        digest_interval_seconds: 3600,
        fields: { title: "title", url: "url" },
      }),
    );
    expect(shown).toEqual({
      label: "Webhook",
      facts: ["Every 1 h", "Sends title, url"],
      body: { kind: "code", text: "POST https://hooks.example.com/***" },
    });
  });

  it("shows a log step and an OpenBower step", () => {
    expect(showStep(step("log", { prefix: "[watch]", delivery: "instant" }))).toEqual({
      label: "Log",
      facts: ["As each post comes", "Logs the whole post"],
      body: { kind: "code", text: "[watch]" },
    });
    expect(
      showStep(step("bower", { url: "https://bower.example.com/***", columns: { c_title: "title" }, delivery: "instant" })),
    ).toEqual({ label: "OpenBower", facts: ["As each post comes", "1 column"], body: { kind: "code", text: "https://bower.example.com/***" } });
  });

  it("names the saved signal an OpenBower step sends to", () => {
    const config = { signal_id: "01J00000000000000000000000", url: null, columns: { c_title: "title" }, delivery: "instant" };
    const named = { ...step("bower", config), resource_name: "Hiring leads" };
    expect(showStep(named)).toEqual({
      label: "OpenBower",
      facts: ["To Hiring leads", "As each post comes", "1 column"],
      body: { kind: "none" },
    });
    // The step's Details say it the same way.
    expect(bindStep(named).settings[0]).toEqual({ label: "Target", value: "To Hiring leads" });
    // Gone since: said as a saved signal, never a blank target.
    expect(showStep(step("bower", config)).facts[0]).toBe("To a saved signal");
  });

  it("shows what a delivery's map sends, another step's output by its field", () => {
    const fields = { title: "title", who: { step: "01J00000000000000000000000", field: "company" } };
    expect(showStep(step("webhook", { url: "https://hooks.example.com/***", method: "POST", delivery: "instant", fields })).facts).toEqual([
      "As each post comes",
      "Sends title, who",
    ]);
    expect(inputSource("title")).toBe("title");
    expect(inputSource(fields.who)).toBe("company from another step");
    expect(sentKeys({ fields: {} })).toEqual([]); // the item as it is: "the whole post"
    expect(showStep(step("log", { prefix: "[w]", delivery: "instant", fields })).facts).toEqual([
      "As each post comes",
      "Logs title, who",
    ]);
  });

  it("lists each OpenBower column's source, another step's output by its field", () => {
    const columns = { c_title: "title", c_who: { step: "01J00000000000000000000000", field: "company" } };
    const settings = bindStep(step("bower", { url: "https://bower.example.com/***", delivery: "instant", columns })).settings;
    expect(settings.find((setting) => setting.label === "Columns")).toEqual({
      label: "Columns",
      list: [
        { name: "c_title", detail: "From title" },
        { name: "c_who", detail: "From company from another step" },
      ],
    });
  });

  it("shows a Slack step's channel or person, connection, delivery and fields, by id until it's named", () => {
    const config = {
      connection_id: "01J00000000000000000000001",
      recipient: { kind: "channel", id: "C0123ABCD", name: "launches" },
      message: "New launch",
      delivery: "instant",
      fields: [
        { label: "Company", input: { step: "01J00000000000000000000000", field: "company" } },
        { label: "Points", input: "score" },
      ],
    };
    const named = { ...step("slack", config), resource_name: "Acme" };
    expect(showStep(named)).toEqual({
      label: "Slack",
      facts: ["#launches", "To Acme", "As each post comes", "2 fields"],
      body: { kind: "quote", text: "New launch" },
    });
    const settings = bindStep(named).settings;
    expect(settings.find((setting) => setting.label === "Connection")).toEqual({ label: "Connection", value: "Acme" });
    // In the step's order, not by name.
    expect(settings.find((setting) => setting.label === "Fields")).toEqual({
      label: "Fields",
      list: [
        { name: "Company", detail: "From company from another step" },
        { name: "Points", detail: "From score" },
      ],
    });
    const unnamed = step("slack", {
      ...config,
      recipient: { kind: "channel", id: "C0123ABCD", name: "" },
      message: "",
      fields: [],
    });
    expect(showStep(unnamed)).toEqual({
      label: "Slack",
      facts: ["channel C0123ABCD", "To a Slack connection", "As each post comes"],
      body: { kind: "none" },
    });
    // To a person: by their name, or their id until it's named.
    const dm = { ...config, recipient: { kind: "user", id: "U0123ABCD", name: "Ada" } };
    expect(showStep(step("slack", dm)).facts[0]).toBe("@Ada");
    expect(bindStep(step("slack", dm)).settings[0]).toEqual({ label: "Person", value: "@Ada" });
    expect(bindStep(named).settings[0]).toEqual({ label: "Channel", value: "#launches" });
    const unnamedDm = { ...config, recipient: { kind: "user", id: "U0123ABCD", name: "" } };
    expect(showStep(step("slack", unnamedDm)).facts[0]).toBe("person U0123ABCD");
  });

  it("reports a built-in config that doesn't fit its contract, and shows the server's summary", () => {
    const error = vi.spyOn(console, "error").mockImplementation(() => {});
    expect(showStep(step("webhook", {}, "POST hooks.example.com"))).toEqual({
      label: "Webhook",
      facts: [],
      body: { kind: "quote", text: "POST hooks.example.com" },
    });
    expect(error).toHaveBeenCalledWith("contract mismatch in a webhook step's config:", expect.anything());
    error.mockRestore();
  });

  it("shows a plugin's step by its kind and the server's summary", () => {
    expect(showStep(step("slack_post", { channel: "#x" }, "posts to #x"))).toEqual({
      label: "slack_post",
      facts: [],
      body: { kind: "quote", text: "posts to #x" },
    });
    expect(showStep(step("slack_post", {})).body).toEqual({ kind: "none" });
  });
});

const RUN = WatchActionRunStateSchema.enum;
// The live queue: queued, running, or a failure still retrying (the server's
// `completed_at IS NULL`).
const UNFINISHED = [RUN.pending, RUN.running, RUN.failed];
// Any state a finished run can have: every state the contract knows except
// the two that are never finished. Derived from the schema, so a state the
// contract gains fails "counts every run" until an outcome counts it.
const FINISHED = WatchActionRunStateSchema.options.filter((state) => state !== RUN.pending && state !== RUN.running);

describe("stepOutcomes", () => {
  const kinds = [...WatchActionKindSchema.options, "slack_post"];

  it.each(kinds)("counts every run of a %s step exactly once", (kind) => {
    const outcomes = stepOutcomes(step(kind, {}));
    for (const [finished, states] of [
      [true, FINISHED],
      [false, UNFINISHED],
    ] as const) {
      for (const state of states) {
        const holding = outcomes.filter((o) => o.finished === finished && o.states.includes(state));
        expect(holding, `${finished ? "finished" : "unfinished"} ${state}`).toHaveLength(1);
      }
    }
  });

  it("names a filter's outcomes in its own words", () => {
    expect(stepOutcomes(step("semantic_filter", {})).map((o) => o.label)).toEqual([
      "passed",
      "filtered out",
      "failed",
      "skipped",
      "waiting",
    ]);
    expect(stepOutcomes(step("webhook", {}))[0]?.label).toBe("delivered");
  });
});

describe("countOutcomes", () => {
  const filter = stepOutcomes(step("semantic_filter", {}));

  it("adds up each outcome's states, in order, keeping zeros", () => {
    const counts = {
      id: "s1",
      finished: { succeeded: 18, gated: 394, failed: 1, errored: 1 },
      unfinished: { pending: 2, running: 1, failed: 2 },
    };
    expect(countOutcomes(filter, counts)).toEqual([
      { key: OUTCOME.DONE, label: "passed", count: 18 },
      { key: OUTCOME.GATED, label: "filtered out", count: 394 },
      { key: OUTCOME.FAILED, label: "failed", count: 2 },
      { key: OUTCOME.WAITING, label: "waiting", count: 5 },
    ]);
    expect(countOutcomes(filter, { id: "s1" }).map((c) => c.count)).toEqual([0, 0, 0, 0]);
  });

  it("shows an outcome the kind doesn't produce only when it happened", () => {
    const log = stepOutcomes(step("log", {}));
    const shown = countOutcomes(log, { id: "s1", finished: { gated: 1, skipped: 3 } });
    expect(shown.map((c) => `${c.count} ${c.label}`)).toEqual(["0 logged", "1 stopped", "0 failed", "3 skipped", "0 waiting"]);
  });
});

describe("unclaimedStates", () => {
  const filter = stepOutcomes(step("semantic_filter", {}));

  it("finds runs in a state no outcome counts, in either half", () => {
    const counts = {
      id: "s1",
      finished: { succeeded: 2, cancelled: 3 },
      unfinished: { pending: 1, succeeded: 4 },
    };
    expect(unclaimedStates(filter, counts)).toEqual(["finished:cancelled", "unfinished:succeeded"]);
  });

  it("is empty when every run is counted", () => {
    const counts = { id: "s1", finished: { succeeded: 2, gated: 1, errored: 1 }, unfinished: { failed: 2 } };
    expect(unclaimedStates(filter, counts)).toEqual([]);
  });

  it("is reported in development when counting", () => {
    const error = vi.spyOn(console, "error").mockImplementation(() => {});
    countOutcomes(filter, { id: "s1", finished: { cancelled: 3 } });
    expect(error).toHaveBeenCalledWith("run states no outcome counts:", ["finished:cancelled"]);
    error.mockClear();
    countOutcomes(filter, { id: "s1", finished: { succeeded: 3 } });
    expect(error).not.toHaveBeenCalled();
    error.mockRestore();
  });
});

describe("a step page's tabs", () => {
  const filter = step("semantic_filter", {});
  const log = step("log", {});
  const counts = {
    id: "s1",
    finished: { succeeded: 18, gated: 394, failed: 1, errored: 1 },
    unfinished: { pending: 2, running: 1, failed: 2 },
  };

  it("reads an outcome key from the URL only when the kind has it", () => {
    expect(isOutcomeKey("gated")).toBe(true);
    expect(isOutcomeKey("nope")).toBe(false);
    expect(stepOutcome(filter, OUTCOME.GATED)?.label).toBe("filtered out");
    expect(stepOutcome(log, OUTCOME.GATED)?.label).toBe("stopped"); // optional, still a real outcome
  });

  it("lists Processed then the kind's outcomes with their counts, Processed the finished ones' sum", () => {
    expect(outcomeTabs(filter, counts, null)).toEqual([
      { key: null, label: "Processed", count: 414 }, // finished in the range; the queue is Waiting's
      { key: OUTCOME.DONE, label: "Passed", count: 18 },
      { key: OUTCOME.GATED, label: "Filtered out", count: 394 },
      { key: OUTCOME.FAILED, label: "Failed", count: 2 },
      { key: OUTCOME.WAITING, label: "Waiting", count: 5 },
    ]);
  });

  it("shows an optional outcome's tab only above 0 or when it's open, and no counts without them", () => {
    expect(outcomeTabs(log, { id: "s1" }, null).map((tab) => tab.label)).toEqual(["Processed", "Logged", "Failed", "Waiting"]);
    expect(outcomeTabs(log, { id: "s1" }, OUTCOME.SKIPPED).map((tab) => tab.label)).toContain("Skipped");
    expect(outcomeTabs(log, null, null).every((tab) => tab.count === undefined)).toBe(true);
  });

  it("bounds a finished tab by the whole range, never the queue", () => {
    const range = { since: "2026-12-01T00:00:00Z", until: "2026-12-02T00:00:00Z" };
    expect(outcomeFilter(stepOutcome(filter, OUTCOME.DONE), range)).toEqual({
      state: ["succeeded"],
      completed_since: range.since,
      completed_until: range.until,
    });
    expect(outcomeFilter(null, { since: range.since, until: null })).toEqual({ completed_since: range.since });
  });

  it("narrows the runs to exactly what each tab counts", () => {
    const since = "2026-12-01T10:00:00Z";
    expect(outcomeFilter(null, { since })).toEqual({ completed_since: since });
    expect(outcomeFilter(stepOutcome(filter, OUTCOME.FAILED), { since })).toEqual({
      state: ["failed", "errored"],
      completed_since: since,
    });
    expect(outcomeFilter(stepOutcome(filter, OUTCOME.WAITING), { since, until: "2026-12-02T00:00:00Z" })).toEqual({
      state: ["pending", "running", "failed"],
      finished: false,
    });
  });
});

describe("bindChain", () => {
  it("binds every step once, numbered from 1 in chain order", () => {
    const chain = bindChain([
      { ...step("semantic_filter", { instructions: "x", threshold: 0.8 }), id: "a" },
      { ...step("log", { prefix: "[x]" }), id: "b" },
    ], { watchPaused: false });
    expect(chain.map((link) => [link.bound.step.id, link.number, link.bound.label])).toEqual([
      ["a", 1, "Filter"],
      ["b", 2, "Log"],
    ]);
  });
});

describe("stepName", () => {
  it("names a step by its place", () => {
    expect(stepName(2, "Filter")).toBe("Step 2: Filter");
  });
});

describe("a step's waiting runs", () => {
  it("adds up its live queue, and says nothing when the counts weren't read", () => {
    expect(waitingOf({ unfinished: { pending: 3, failed: 1 } })).toBe(4);
    expect(waitingOf({ unfinished: {} })).toBe(0);
    expect(waitingOf({})).toBe(0);
    expect(waitingOf(null)).toBeNull();
    expect(waitingOf(undefined)).toBeNull();
  });
});
