// What a form shows under its fields: every shape the API refuses a write with.
import { describe, expect, it } from "vitest";

import { fieldErrors } from "./field-errors";

describe("fieldErrors", () => {
  it("keys DRF field lists by name, first message only", () => {
    expect(fieldErrors({ name: ["This field may not be blank.", "Too long."] })).toEqual({
      name: "This field may not be blank.",
    });
  });

  it("dots nested objects and keeps Pydantic's bracketed paths attached", () => {
    expect(
      fieldErrors({
        data: { retention_days: ["Ensure this value is less than or equal to 365."] },
        sources: { "[0].spec.rss.url": ["Input should be a valid URL"] },
      }),
    ).toEqual({
      "data.retention_days": "Ensure this value is less than or equal to 365.",
      "sources[0].spec.rss.url": "Input should be a valid URL",
    });
  });

  it("reads a field's plain message list and skips the refusal's own detail", () => {
    expect(fieldErrors({ detail: "nope", error: "bad", sources: ["at most 1000 sources at a time"] })).toEqual({
      sources: "at most 1000 sources at a time",
    });
  });

  it("is empty for anything that is not a field map", () => {
    expect(fieldErrors(null)).toEqual({});
    expect(fieldErrors("oops")).toEqual({});
    expect(fieldErrors([1, 2])).toEqual({});
  });
});
