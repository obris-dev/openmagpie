import { afterEach, describe, expect, it, vi } from "vitest";
import { FAILURE, RESULT, watchActions, type ApiResult } from "@magpie/api-utils";
import type { BowerConnectResponse } from "@magpie/schema";

import { announceSignalSaved } from "@/app/_lib/signal-channel";

import {
  BOWER_FORM,
  CONNECT_MAYBE_MADE,
  STEP_SIGNAL_FIELD,
  NEW_SIGNAL_START,
  startedFrom,
  withNewSignal,
  type BowerValues,
} from "../../_lib/step-forms";
import { bowerSave } from "./bower-save";
import type { SaveContext } from "./view";

vi.mock("@/app/_lib/signal-channel", () => ({ announceSignalSaved: vi.fn() }));

const WATCH = "01JWATCH000000000000000000";
const SIGNAL = "01JSIGNAL00000000000000000";

const STARTING: BowerConnectResponse = {
  dry_run: true,
  external_id: null,
  signal_id: null,
  action: null,
  signal_name: "Hiring watch",
  columns: [{ key: "", label: "Title", type: "text", field: "title", source: "title" }],
  unmatched_fields: [],
  left_out_fields: [],
};

/** A step with New signal picked and its starting columns read. */
function picked(): BowerValues {
  return { ...withNewSignal(BOWER_FORM.empty()), newSignal: startedFrom(STARTING) };
}

/** Run the save for `values` at a new last step, the connect answering
 * `res`: what it came back with, the values it set, and what was sent. */
async function saved(res: ApiResult<BowerConnectResponse>, values = picked(), place: SaveContext<BowerValues>["place"] = { insertAt: 2, atEnd: true }) {
  const connect = vi.spyOn(watchActions, "connectBower").mockResolvedValue(res);
  const apply = vi.fn<(next: BowerValues) => void>();
  const run = bowerSave(values);
  if (!run) throw new Error("New signal is picked: the save is the connect");
  const outcome = await run({ watchId: WATCH, place, apply });
  return { outcome, applied: apply.mock.calls.map(([next]) => next), sent: connect.mock.calls };
}

function failure(fields: Partial<Extract<ApiResult<BowerConnectResponse>, { status: "error" }>>): ApiResult<BowerConnectResponse> {
  return { status: RESULT.ERROR, reason: FAILURE.REFUSED, message: "said", ...fields };
}

afterEach(() => vi.clearAllMocks());

describe("an OpenBower step's save with a new signal", () => {
  it("is a plain step save without one", () => {
    expect(bowerSave(BOWER_FORM.empty())).toBeNull();
  });

  it("sends the signal with the step's place (an edit by id), and once saved announces the signal", async () => {
    const { outcome, sent } = await saved(
      { status: RESULT.OK, data: { ...STARTING, dry_run: false, signal_id: SIGNAL } },
      picked(),
      { stepId: "01JSTEP0000000000000000000", rank: 1 },
    );
    expect(sent).toEqual([[WATCH, expect.objectContaining({ new_signal: true, name: "Hiring watch", step_id: "01JSTEP0000000000000000000" })]]);
    expect(outcome).toEqual({ saved: true });
    expect(announceSignalSaved).toHaveBeenCalledWith({ id: SIGNAL, created: true });
  });

  it("saved with an answer that didn't read: closes, nothing to announce", async () => {
    const { outcome } = await saved(failure({ reason: FAILURE.CONTRACT, httpStatus: 201 }));
    expect(outcome).toEqual({ saved: true });
    expect(announceSignalSaved).not.toHaveBeenCalled();
  });

  it("maybe made: says to check first, and the page reads again", async () => {
    const { outcome, applied } = await saved(failure({ httpStatus: 502 }));
    expect(outcome).toEqual({ saved: false, error: CONNECT_MAYBE_MADE, refresh: true });
    expect(applied).toEqual([]);
  });

  it("the signal saved and the step not: the form points at it, said in the drawer's words", async () => {
    const body = { error: "step_not_saved", detail: "…", signal_id: SIGNAL, signal_name: "Leads", column_map: { f_title: "title" } };
    const { outcome, applied } = await saved(failure({ httpStatus: 409, code: "step_not_saved", body }));
    expect(outcome).toEqual({ saved: false, status: "Leads was made in OpenBower and saved, but the step wasn't. Add step to save it." });
    expect(applied[0]).toMatchObject({ signalId: SIGNAL, newSignal: null });
    expect(announceSignalSaved).toHaveBeenCalledWith({ id: SIGNAL, created: true });
  });

  it("not connected: the line stands in for the name and columns, and takes the focus", async () => {
    const { outcome, applied } = await saved(failure({ httpStatus: 409, code: "connection_missing" }));
    expect(outcome).toEqual({ saved: false, focus: STEP_SIGNAL_FIELD.LINE });
    expect(applied[0]?.newSignal).toMatchObject({ start: NEW_SIGNAL_START.NOT_CONNECTED, name: "Hiring watch" });
  });

  it("the step deleted elsewhere: the drawer closes and says so", async () => {
    const { outcome, applied } = await saved(failure({ httpStatus: 400, body: { step_id: ["this watch has no OpenBower step s9"] } }), picked(), {
      stepId: "01JSTEP0000000000000000000",
      rank: 1,
    });
    expect(outcome).toEqual({ saved: false, gone: true });
    expect(applied).toEqual([]);
  });

  it("refused: under its fields, the rest above the buttons", async () => {
    const { outcome } = await saved(failure({ httpStatus: 400, body: { name: ["Another signal is named Leads."] } }));
    expect(outcome).toEqual({ saved: false, fields: { [STEP_SIGNAL_FIELD.NAME]: "Another signal is named Leads." }, error: undefined });
  });
});
