import { describe, expect, it } from "vitest";
import { FAILURE, RESULT } from "@magpie/api-utils";
import type { SlackChannel, SlackUser } from "@magpie/schema";

import { READ } from "../use-read";
import {
  LIST_FAILURE,
  POST_TO_OPTION,
  POST_TO_SHOWN,
  enteredPick,
  listFailureOf,
  pickedNote,
  postToOptions,
  type ListRead,
  type PostToLists,
} from "./slack-post-to";

const channels = (complete = true): ListRead<SlackChannel> => ({
  status: READ.OK,
  data: {
    complete,
    items: [
      { id: "C1", name: "alerts", is_private: false, is_member: true },
      { id: "C2", name: "leads", is_private: true, is_member: true },
      { id: "C3", name: "general", is_private: false, is_member: false },
    ],
  },
});
const users = (complete = true): ListRead<SlackUser> => ({
  status: READ.OK,
  data: {
    complete,
    items: [
      { id: "U1", name: "Ada", real_name: "Ada Lovelace", handle: "ada" },
      { id: "U2", name: "Lin Turing", real_name: "", handle: "lin" },
    ],
  },
});
const failed = { status: READ.ERROR, failure: { why: LIST_FAILURE.FAILED } } as const;
const lists = (over: Partial<PostToLists> = {}): PostToLists => ({ channel: channels(), user: users(), ...over });
const labels = (query: string, over: Partial<PostToLists> = {}) =>
  postToOptions(lists(over), query).map((option) => option.label);

describe("Post to's choices", () => {
  it("lists channels, then people, each in its group", () => {
    const options = postToOptions(lists(), "");
    expect(options.map((option) => [option.group, option.label, option.aside])).toEqual([
      ["Channels", "#alerts", null],
      ["Channels", "#leads", "Private"],
      ["Channels", "#general", null],
      ["People", "Ada", "@ada"],
      ["People", "Lin Turing", "@lin"],
    ]);
    expect(options[3]!.pick).toEqual({ kind: "user", id: "U1", name: "Ada" });
  });

  it("finds by the one rule for grouped pickers: by word, a heading keeping its group", () => {
    expect(labels("lovelace")).toEqual(["Ada"]);
    expect(labels("turing lin")).toEqual(["Lin Turing"]);
    expect(labels("@ada")).toEqual(["Ada"]);
    expect(labels("#leads")).toEqual(["#leads"]);
    expect(labels("people")).toEqual(["Ada", "Lin Turing"]);
  });

  it("ends a group that stopped short, or couldn't be read, with a way to enter an id", () => {
    expect(labels("nothing", { channel: channels(false), user: failed })).toEqual([
      "Enter a channel id",
      "Enter a person's id",
    ]);
    expect(labels("nothing", { user: { status: READ.LOADING } })).toEqual([]);
  });

  it("shows a long group's first ones, saying the rest are found by typing", () => {
    const many: ListRead<SlackUser> = {
      status: READ.OK,
      data: {
        complete: true,
        items: Array.from({ length: POST_TO_SHOWN + 5 }, (_, at) => ({ id: `U${at}`, name: `P${at}`, real_name: "", handle: "" })),
      },
    };
    const people = postToOptions(lists({ user: many }), "").filter((option) => option.kind === "user");
    expect(people).toHaveLength(POST_TO_SHOWN + 1);
    expect(people.at(-1)).toEqual(expect.objectContaining({ role: POST_TO_OPTION.MORE, label: "Type to find the other 5" }));
  });
});

describe("what Post to says of the pick", () => {
  it("asks for the app to be invited to a public channel it isn't in", () => {
    const pick = { kind: "channel", id: "C3", name: "general" } as const;
    expect(pickedNote(pick, lists(), "OpenMagpie")).toBe("Invite the app to it first: /invite @OpenMagpie");
    expect(pickedNote({ ...pick, id: "C1" }, lists(), "OpenMagpie")).toBeNull();
  });

  it("says a pick is gone only from a list Slack gave whole", () => {
    const gone = { kind: "user", id: "U9", name: "Old" } as const;
    expect(pickedNote(gone, lists(), null)).toBe("This person is gone from the workspace. Pick another.");
    expect(pickedNote(gone, lists({ user: users(false) }), null)).toBeNull();
    expect(pickedNote(gone, lists({ user: { status: READ.LOADING } }), null)).toBeNull();
  });

  it("shows an id's box for a pick its list stopped short of or couldn't read", () => {
    const typed = { kind: "user", id: "U9", name: "" } as const;
    expect(enteredPick(typed, lists({ user: users(false) }))).toBe(true);
    expect(enteredPick(typed, lists({ user: failed }))).toBe(true);
    expect(enteredPick(typed, lists())).toBe(false);
    expect(enteredPick({ ...typed, id: "U1" }, lists({ user: users(false) }))).toBe(false);
  });
});

describe("why a list couldn't be read", () => {
  const refused = (httpStatus: number, code?: string) =>
    ({ status: RESULT.ERROR, reason: FAILURE.REFUSED, message: "Slack won't take the token.", httpStatus, code }) as const;

  it("reads the server's answer", () => {
    expect(listFailureOf(refused(409))).toEqual({ why: LIST_FAILURE.RECONNECT, message: "Slack won't take the token." });
    expect(listFailureOf(refused(429))).toEqual({ why: LIST_FAILURE.BUSY });
    expect(listFailureOf(refused(503))).toEqual({ why: LIST_FAILURE.BUSY });
    expect(listFailureOf(refused(502))).toEqual({ why: LIST_FAILURE.FAILED });
    expect(listFailureOf({ ...refused(404, "not_found"), reason: FAILURE.MISSING })).toEqual({ why: LIST_FAILURE.GONE });
  });
});
