import { ApiError, GENERIC_FAILURE, UNREACHABLE_FAILURE } from "@magpie/api-utils";
import { describe, expect, it } from "vitest";

import { authRefusal, missingFields } from "./auth-refusal";

// The server's own words (apps/core/auth_api).
const EMAIL_TAKEN = "An account with this email already exists. Sign in instead.";
const refused = (status: number, body: unknown) => new ApiError(status, body, `Request failed with status ${status}`);

describe("authRefusal", () => {
  it("puts a refused password under Password, not in the box", () => {
    expect(authRefusal(refused(400, { password: ["This password is too common."] }))).toEqual({
      fields: { password: "This password is too common." },
      footer: "",
    });
  });

  it("puts each field's first reason under it", () => {
    const body = {
      email: ["Enter a valid email address."],
      password: ["This password is too short. It must contain at least 8 characters.", "This password is too common."],
    };
    expect(authRefusal(refused(400, body))).toEqual({
      fields: {
        email: "Enter a valid email address.",
        password: "This password is too short. It must contain at least 8 characters.",
      },
      footer: "",
    });
  });

  it("puts an email in use under Email, where the server names it", () => {
    const body = { error: "email_taken", detail: EMAIL_TAKEN, email: [EMAIL_TAKEN] };
    expect(authRefusal(refused(409, body))).toEqual({ fields: { email: EMAIL_TAKEN }, footer: "" });
  });

  it("says a reason no field shows in the box, beside the fields' own", () => {
    const body = { password: ["This password is too common."], non_field_errors: ["Something about the whole form."] };
    expect(authRefusal(refused(400, body))).toEqual({
      fields: { password: "This password is too common." },
      footer: "Something about the whole form.",
    });
    expect(authRefusal(refused(409, { error: "x", detail: "A reason with no field." }))).toEqual({
      fields: {},
      footer: "A reason with no field.",
    });
  });

  it("reads only a 400's or 409's words; anything else is the general line", () => {
    const hosted = { error: "hosted_deployment", detail: "This deployment doesn't host accounts." };
    expect(authRefusal(refused(403, hosted))).toEqual({ fields: {}, footer: GENERIC_FAILURE });
    expect(authRefusal(refused(429, { email: ["Slow down."] }))).toEqual({ fields: {}, footer: GENERIC_FAILURE });
    expect(authRefusal(refused(502, "<html>Bad gateway</html>"))).toEqual({ fields: {}, footer: GENERIC_FAILURE });
  });

  it("says the server couldn't be reached when nothing answered", () => {
    expect(authRefusal(new TypeError("Failed to fetch"))).toEqual({ fields: {}, footer: UNREACHABLE_FAILURE });
    expect(authRefusal(new Error("not the shape we expected"))).toEqual({ fields: {}, footer: GENERIC_FAILURE });
  });
});

describe("missingFields", () => {
  it("says Required under each empty field, a blank email included", () => {
    expect(missingFields({ email: "  ", password: "" })).toEqual({ email: "Required", password: "Required" });
    expect(missingFields({ email: "a@example.com", password: "x" })).toEqual({});
  });
});
