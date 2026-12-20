import { describe, expect, it } from "vitest";

import { REQUIRED } from "@/app/_lib/form-copy";
import { EMPTY_FEED_FIELDS, FEED_FIELD, checkFeedFields, editedFeedFields } from "./feed-form";

describe("a feed's own fields", () => {
  it("say Required for a blank name, as every form does", () => {
    expect(checkFeedFields({ ...EMPTY_FEED_FIELDS, name: "  " })[FEED_FIELD.NAME]).toBe(REQUIRED);
    expect(checkFeedFields({ ...EMPTY_FEED_FIELDS, name: "Jobs" })[FEED_FIELD.NAME]).toBeUndefined();
  });

  it("name the fields an edit changed, so only their messages clear", () => {
    const before = { ...EMPTY_FEED_FIELDS, name: "Jobs" };
    expect(editedFeedFields(before, before)).toEqual([]);
    expect(editedFeedFields(before, { ...before, name: "Jobs board" })).toEqual([FEED_FIELD.NAME]);
    expect(editedFeedFields(before, { ...before, poll: { ...before.poll, amount: "10" } })).toEqual([FEED_FIELD.POLL]);
    expect(editedFeedFields(before, { ...before, poll: { ...before.poll, unit: "hours" } })).toEqual([FEED_FIELD.POLL]);
    expect(editedFeedFields(before, { ...before, retentionDays: "7" })).toEqual([FEED_FIELD.RETENTION]);
  });
});
