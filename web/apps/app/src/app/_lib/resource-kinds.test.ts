import { describe, expect, it } from "vitest";
import { ActionResourceKindSchema, CONNECTION_KIND_FACTS } from "@magpie/schema";
import { EDIT_PARAM, NEW_PARAM } from "@magpie/api-utils";

import { CONNECTION_KINDS_WEB, isListedConnectionKind } from "./connection-kinds";
import { RESOURCE_KINDS, connectionResourceOf } from "./resource-kinds";

describe("resource-kinds", () => {
  it("has a resource kind for every one the server names, each keyed by its own", () => {
    expect(Object.keys(RESOURCE_KINDS).sort()).toEqual([...ActionResourceKindSchema.options].sort());
    for (const [resourceKind, resource] of Object.entries(RESOURCE_KINDS)) {
      expect(resource.resourceKind).toBe(resourceKind);
    }
  });

  it("finds a listed connection kind's by the resource a step names it as, with its Settings page", () => {
    for (const kind of Object.keys(CONNECTION_KINDS_WEB).filter(isListedConnectionKind)) {
      const resource = connectionResourceOf(kind);
      expect(resource.resourceKind).toBe(CONNECTION_KIND_FACTS[kind].stepResource);
      expect(resource.routes.page).toBe(`/settings/${kind}`);
      expect(resource.routes.make).toBe(`/settings/${kind}?${NEW_PARAM}=1`);
      expect(resource.routes.edit("c1")).toBe(`/settings/${kind}?${EDIT_PARAM}=c1`);
    }
  });

  it("asks what to do about the last one only of a kind that keeps a default", () => {
    expect(RESOURCE_KINDS.llm_connection.lastInUseFix).toBeTruthy();
    expect(RESOURCE_KINDS.slack_connection.lastInUseFix).toBeUndefined();
  });
});
