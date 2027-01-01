import { describe, expect, it } from "vitest";
import type { ConnectionStatusResponse } from "@magpie/schema";

import { CONNECTION_STATUS, connectionStatusOf } from "./connection-status";

describe("a connection's status", () => {
  const unchecked: ConnectionStatusResponse = {
    available: false,
    checked_at: null,
    checking: false,
    field: null,
    problem: null,
    unreachable_reason: null,
    service_name: null,
  };
  const checked: ConnectionStatusResponse = { ...unchecked, available: true, checked_at: "2026-12-29T10:00:00Z" };

  it("says not checked yet, or checking, before its first check", () => {
    expect(connectionStatusOf(undefined).label).toBe(CONNECTION_STATUS.NOT_CHECKED);
    expect(connectionStatusOf({ ...unchecked, checking: true }).label).toBe(CONNECTION_STATUS.CHECKING);
  });

  it("says reachable, a problem it answered with, or what it couldn't reach", () => {
    expect(connectionStatusOf(checked)).toMatchObject({ label: CONNECTION_STATUS.REACHABLE, reason: null });
    expect(connectionStatusOf({ ...checked, problem: "doesn't serve m1" })).toMatchObject({
      label: CONNECTION_STATUS.PROBLEM,
      reason: "doesn't serve m1",
    });
    expect(connectionStatusOf({ ...checked, available: false, unreachable_reason: "timed out" })).toMatchObject({
      label: CONNECTION_STATUS.UNREACHABLE,
      reason: "timed out",
    });
  });
});
