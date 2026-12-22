import { ApiError } from "@magpie/api-utils";
import { describe, expect, it } from "vitest";

import { authRefusal } from "./auth-refusal";

const FALLBACK = "Unable to create your account. Please try again.";
const refused = (status: number, body: unknown) => new ApiError(status, body, `Request failed with status ${status}`);

describe("authRefusal", () => {
  it("puts a refused password under Password, not in the box", () => {
    expect(authRefusal(refused(400, { password: ["This password is too common."] }), FALLBACK)).toEqual({
      fields: { password: "This password is too common." },
      form: "",
    });
  });

  it("puts each field's first reason under it", () => {
    const body = {
      email: ["Enter a valid email address."],
      password: ["This password is too short. It must contain at least 8 characters.", "This password is too common."],
    };
    expect(authRefusal(refused(400, body), FALLBACK)).toEqual({
      fields: {
        email: "Enter a valid email address.",
        password: "This password is too short. It must contain at least 8 characters.",
      },
      form: "",
    });
  });

  it("says the server's detail in the box (an email taken, wrong credentials)", () => {
    const taken = refused(409, { error: "email_taken", detail: "An account with this email already exists." });
    expect(authRefusal(taken, FALLBACK)).toEqual({ fields: {}, form: "An account with this email already exists." });
    expect(authRefusal(refused(401, { detail: "Invalid email or password." }), FALLBACK).form).toBe(
      "Invalid email or password.",
    );
  });

  it("says a reason no field shows in the box", () => {
    expect(authRefusal(refused(400, { non_field_errors: ["Something about the whole form."] }), FALLBACK)).toEqual({
      fields: {},
      form: "Something about the whole form.",
    });
  });

  it("falls back when nothing came back to say", () => {
    expect(authRefusal(new TypeError("Failed to fetch"), FALLBACK)).toEqual({ fields: {}, form: FALLBACK });
    expect(authRefusal(refused(502, "<html>Bad gateway</html>"), FALLBACK)).toEqual({ fields: {}, form: FALLBACK });
  });
});
