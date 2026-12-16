import { describe, expect, it } from "vitest";
import { fieldErrors } from "@magpie/api-utils";

import {
  HEADER_PART,
  authorizationOf,
  MASKED,
  SECRET_PATH,
  WEBHOOK_FIELD,
  WEBHOOK_FORM,
  headerPath,
  editedFields,
  headerRow,
  savedEntryError,
  secretError,
  stepFieldErrors,
  targetAdvancedError,
  editRefusal,
  unreadableNote,
  withoutEdited,
  type WebhookValues,
} from ".";

/** A saved step as the server sends it back: URL and header values masked. */
const SAVED = {
  url: "https://hooks.example.com/***",
  method: "PUT",
  headers: { Authorization: MASKED, "X-Team": MASKED },
  fields: { title: "title" },
  delivery: "instant",
  digest_interval_seconds: 0,
  later_setting: true,
};

const filled = (values: Partial<WebhookValues>): WebhookValues => ({
  ...WEBHOOK_FORM.empty(),
  url: "https://hooks.example.com/in",
  ...values,
});

describe("a new webhook step", () => {
  it("starts empty, POST, with title and url in batches every 15 minutes, and asks for a URL", () => {
    const values = WEBHOOK_FORM.empty();
    expect(values.method).toBe("POST");
    expect(WEBHOOK_FORM.check(values)).toEqual({ required: [WEBHOOK_FIELD.URL], problems: {} });
    expect(WEBHOOK_FORM.toConfig(filled({}))).toEqual({
      url: "https://hooks.example.com/in",
      method: "POST",
      headers: {},
      fields: { title: "title", url: "url" },
      delivery: "digest",
      digest_interval_seconds: 900,
    });
  });

  it("sends a token on its own as Bearer, and a value naming its scheme as typed", () => {
    const sent = (secret: string) => WEBHOOK_FORM.toConfig(filled({ secret })).headers;
    expect(sent(" s3cret ")).toEqual({ Authorization: "Bearer s3cret" });
    expect(sent("Bearer s3cret")).toEqual({ Authorization: "Bearer s3cret" });
    expect(sent("Basic dXNlcjpwYXNz")).toEqual({ Authorization: "Basic dXNlcjpwYXNz" });
    expect(sent("token ghp_abc")).toEqual({ Authorization: "token ghp_abc" });
  });
});

describe("a saved webhook step", () => {
  it("saves untouched a step the CLI saved with headers the form wouldn't take", () => {
    // Names with a space, the same name in two cases, a second Authorization:
    // the server took them, so left as they are they go back as they came.
    const cli = {
      ...SAVED,
      headers: { Authorization: MASKED, authorization: MASKED, "X Team": MASKED, "x-team": MASKED, "X-TEAM": MASKED },
    };
    const values = WEBHOOK_FORM.fromConfig(cli);
    expect(values.secret).toBe(MASKED);
    expect(values.headers.map((row) => row.name)).toEqual(["authorization", "X Team", "x-team", "X-TEAM"]);
    expect(WEBHOOK_FORM.check(values)).toEqual({ required: [], problems: {} });
    expect(WEBHOOK_FORM.toConfig(values, cli).headers).toEqual(cli.headers);
    // Renamed, a header is held to the rules again.
    const renamed = { ...values, headers: values.headers.map((row, at) => (at === 1 ? { ...row, name: "X Teams" } : row)) };
    expect(WEBHOOK_FORM.check(renamed).problems[headerPath(1, HEADER_PART.NAME)]).toBe(
      "Use a name without spaces or marks like : / ( ).",
    );
  });

  it("keeps a saved URL the server could only send back as the bare sentinel", () => {
    const values = WEBHOOK_FORM.fromConfig({ ...SAVED, url: MASKED });
    expect(WEBHOOK_FORM.check(values)).toEqual({ required: [], problems: {} });
    expect(WEBHOOK_FORM.toConfig(values, SAVED).url).toBe(MASKED);
  });

  it("sends back what it was shown, so the server keeps the saved URL, secret and headers", () => {
    const values = WEBHOOK_FORM.fromConfig(SAVED);
    expect(values.secret).toBe(MASKED);
    expect(values.headers.map((row) => row.name)).toEqual(["X-Team"]);
    expect(WEBHOOK_FORM.check(values)).toEqual({ required: [], problems: {} });
    expect(WEBHOOK_FORM.toConfig(values, SAVED)).toEqual(SAVED);
  });

  it("takes a saved authorization header in any case as the Secret, and keeps it under its saved name", () => {
    const cli = { ...SAVED, headers: { authorization: MASKED, "X-Team": MASKED } };
    const values = WEBHOOK_FORM.fromConfig(cli);
    expect(values.secret).toBe(MASKED);
    expect(values.headers.map((row) => row.name)).toEqual(["X-Team"]);
    expect(WEBHOOK_FORM.check(values)).toEqual({ required: [], problems: {} });
    expect(WEBHOOK_FORM.toConfig(values, cli).headers).toEqual(cli.headers);
    // A new one replaces it, under the usual name.
    expect(WEBHOOK_FORM.toConfig({ ...values, secret: "new" }, cli).headers).toEqual({
      Authorization: "Bearer new",
      "X-Team": MASKED,
    });
  });

  it("drops the Authorization header when the Secret is cleared", () => {
    const values = { ...WEBHOOK_FORM.fromConfig(SAVED), secret: "" };
    expect(WEBHOOK_FORM.toConfig(values, SAVED).headers).toEqual({ "X-Team": MASKED });
  });

  it("asks for a saved header's value again when it's renamed (the server keeps a value by its name)", () => {
    const values = WEBHOOK_FORM.fromConfig(SAVED);
    const renamed = { ...values, headers: values.headers.map((row) => ({ ...row, name: "X-Group" })) };
    expect(WEBHOOK_FORM.check(renamed).problems).toEqual({ [headerPath(0, HEADER_PART.VALUE)]: "Enter its value again." });
  });
});

describe("checking a webhook step", () => {
  it("takes an http(s) URL with a host", () => {
    expect(WEBHOOK_FORM.check(filled({ url: "hooks.example.com" })).problems[WEBHOOK_FIELD.URL]).toBe(
      "Use a full URL, starting https://.",
    );
    // Another scheme typed after the box's own (`https://` + `ftp://x`).
    expect(WEBHOOK_FORM.check(filled({ url: "https://ftp://example.com/x" })).problems[WEBHOOK_FIELD.URL]).toBe(
      "Use an http or https URL.",
    );
    expect(WEBHOOK_FORM.check(filled({ url: "http://localhost:8080/in" })).problems).toEqual({});
  });

  it("refuses a URL the server would save but never reach: a backslash, a space, no host", () => {
    // A browser reads `\\` as `/`; the server's parser reads it into the host.
    for (const url of ["https://hooks.example.com\\in", "https://hooks.example.com/a b", "https:///in", "https://h.example.com:99999/x"]) {
      expect(WEBHOOK_FORM.check(filled({ url })).problems[WEBHOOK_FIELD.URL]).toBe(
        "Check the URL: it isn't one a browser can open.",
      );
    }
  });

  it("asks each header for a name the server takes, one of a kind, not the Secret's, and a value", () => {
    const headers = [
      headerRow("", "x"),
      headerRow("X Team", "x"),
      headerRow("authorization", "x"),
      headerRow("X-Team", "x"),
      headerRow("x-team", ""),
      headerRow("X-Blank", "   "),
    ];
    expect(WEBHOOK_FORM.check(filled({ headers }))).toEqual({
      required: [headerPath(0, HEADER_PART.NAME), headerPath(4, HEADER_PART.VALUE), headerPath(5, HEADER_PART.VALUE)],
      problems: {
        [headerPath(1, HEADER_PART.NAME)]: "Use a name without spaces or marks like : / ( ).",
        [headerPath(2, HEADER_PART.NAME)]: "Put this in Secret.",
        [headerPath(4, HEADER_PART.NAME)]: "Another header is named x-team.",
      },
    });
  });

  it("names a method off POST and the headers under Advanced", () => {
    expect(WEBHOOK_FORM.changed(filled({}))).toEqual([]);
    expect(WEBHOOK_FORM.changed(filled({ method: "PATCH", headers: [headerRow("X-A", "1")] }))).toEqual([
      "PATCH",
      "1 header",
    ]);
  });
});

describe("the server's refusal of a webhook step", () => {
  it("says a policy refusal (a blocked URL, a masked secret) above the buttons, as the server sends it for the step", () => {
    const body = { config: ["url rejected: private address"] };
    const { fields, other } = stepFieldErrors(fieldErrors(body), WEBHOOK_FORM.fields, WEBHOOK_FORM.maps);
    expect(fields).toEqual({});
    expect(other).toBe("url rejected: private address");
  });

  it("lands a refusal of the URL's shape on the URL", () => {
    const body = { config: { url: ["URL must be http(s)"] } };
    const { fields, other } = stepFieldErrors(fieldErrors(body), WEBHOOK_FORM.fields, WEBHOOK_FORM.maps);
    expect(other).toBeNull();
    expect(fields[WEBHOOK_FIELD.URL]).toBe("URL must be http(s)");
  });

  it("would land one keyed by a header under the Secret or that header (no server path sends one yet)", () => {
    const body = { config: { "headers.Authorization": ["too long"], "headers.X-Team": ["bad"] } };
    const { fields } = stepFieldErrors(fieldErrors(body), WEBHOOK_FORM.fields, WEBHOOK_FORM.maps);
    expect(fields[SECRET_PATH]).toBe("too long");
    expect(savedEntryError(fields, WEBHOOK_FIELD.HEADERS, "X-Team")).toBe("bad");
  });

  it("clears only the Secret's message when the Secret is typed in", () => {
    const errors = { [SECRET_PATH]: "too long", "headers.X-Team": "bad" };
    const before = WEBHOOK_FORM.fromConfig(SAVED);
    const edited = editedFields(WEBHOOK_FORM, before, { ...before, secret: "new" });
    expect(withoutEdited(errors, edited)).toEqual({ "headers.X-Team": "bad" });
  });
});

describe("the Secret and headers as sent", () => {
  it("sends a scheme with one space after it, and refuses a scheme on its own", () => {
    expect(authorizationOf("abc")).toBe("Bearer abc");
    expect(authorizationOf(" bearer   abc ")).toBe("bearer abc");
    expect(authorizationOf("Bearer\tabc")).toBe("Bearer abc");
    expect(WEBHOOK_FORM.check(filled({ secret: "Bearer  " })).problems[SECRET_PATH]).toBe("Add the token after Bearer.");
  });

  it("trims a header's value, but sends a kept one masked", () => {
    const sent = WEBHOOK_FORM.toConfig(filled({ headers: [headerRow("X-A", " tok "), headerRow("X-B", MASKED, "X-B")] }));
    expect(sent.headers).toEqual({ "X-A": "tok", "X-B": MASKED });
  });

  it("asks a new header for its real value, not the masked stand-in", () => {
    expect(WEBHOOK_FORM.check(filled({ headers: [headerRow("X-A", MASKED)] })).problems).toEqual({
      [headerPath(0, HEADER_PART.VALUE)]: "Enter its real value.",
    });
  });

  it("finds the Secret's message under any case of its header, and opens Advanced only for the others", () => {
    expect(secretError({ "headers.authorization": "too long" })).toBe("too long");
    expect(targetAdvancedError({ "headers.authorization": "too long" })).toBe(false);
    expect(targetAdvancedError({ "headers.X-Team": "bad" })).toBe(true);
    expect(targetAdvancedError({ method: "bad" })).toBe(true);
  });
});

describe("a saved step the form can't show", () => {
  it("names each setting newer than the app, so the step isn't edited and nothing is guessed", () => {
    expect(WEBHOOK_FORM.unreadable?.(SAVED)).toEqual([]);
    const newer = {
      ...SAVED,
      method: "DELETE",
      delivery: "hourly",
      headers: { "X-Team": 3 },
      fields: { who: { step: "s1" } },
    };
    expect(WEBHOOK_FORM.unreadable?.(newer)).toEqual(["Delivery", "What it sends", "Method", "Headers"]);
    expect(unreadableNote(["Method"])).toBe(
      "This step has a setting the app can't show yet (Method), so it can't be edited here.",
    );
  });

  it("refuses a saved step whose settings didn't come, rather than drawing it as a new one", () => {
    const unreadable = (config: Record<string, unknown>) => WEBHOOK_FORM.unreadable?.(config) ?? [];
    expect(editRefusal(true, undefined, unreadable)).toBe("This step's settings can't be read here, so it can't be edited.");
    expect(editRefusal(true, SAVED, unreadable)).toBeNull();
    expect(editRefusal(true, { ...SAVED, method: "DELETE" }, unreadable)).toContain("(Method)");
    expect(editRefusal(false, undefined, unreadable)).toBeNull();
  });
});
