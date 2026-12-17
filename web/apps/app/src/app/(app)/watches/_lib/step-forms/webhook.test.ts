import { describe, expect, it } from "vitest";
import { fieldErrors } from "@magpie/api-utils";

import { savedEntryError, withoutEdited } from "@/app/_lib/form-check";
import { MASKED } from "@/app/_lib/masked";
import { AUTH_KIND, AUTH_PATH, HEADER_PART, headerPath, headerRow, targetAdvancedError } from "@/app/_lib/webhook-target";

import {
  OWN_URL,
  WEBHOOK_FIELD,
  WEBHOOK_FORM,
  editedFields,
  stepFieldErrors,
  editRefusal,
  unreadableNote,
  type WebhookValues,
} from ".";

/** A saved step as the server sends it back: URL, auth secret and header
 * values masked. */
const SAVED = {
  url: "https://hooks.example.com/***",
  method: "PUT",
  headers: { "X-Team": MASKED },
  auth: { kind: "bearer", token: MASKED },
  fields: { title: "title" },
  delivery: "instant",
  digest_interval_seconds: 0,
  later_setting: true,
};

const auth = (values: Partial<WebhookValues["auth"]>) => ({ ...WEBHOOK_FORM.empty().auth, ...values });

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
      auth: null,
      fields: { title: "title", url: "url" },
      delivery: "digest",
      digest_interval_seconds: 900,
      webhook_id: null,
    });
  });

  it("sends only the picked kind's values, trimmed, for the server to build the header", () => {
    const typed = { token: " tok ", username: " ops ", password: "pw", header: " X-API-Key ", key: "k1" };
    const sent = (kind: WebhookValues["auth"]["kind"]) => WEBHOOK_FORM.toConfig(filled({ auth: auth({ ...typed, kind }) })).auth;
    expect(sent(AUTH_KIND.NONE)).toBeNull();
    expect(sent(AUTH_KIND.BEARER)).toEqual({ kind: "bearer", token: "tok" });
    expect(sent(AUTH_KIND.BASIC)).toEqual({ kind: "basic", username: "ops", password: "pw" });
    expect(sent(AUTH_KIND.API_KEY)).toEqual({ kind: "api_key", header: "X-API-Key", key: "k1" });
  });
});

describe("where a webhook step sends", () => {
  it("sends to a saved webhook with none of its own target, and asks nothing of one", () => {
    const values = { ...WEBHOOK_FORM.empty(), sendTo: "wh1" };
    expect(WEBHOOK_FORM.check(values)).toEqual({ required: [], problems: {} });
    expect(WEBHOOK_FORM.toConfig(values)).toMatchObject({ webhook_id: "wh1", url: null, method: "POST", headers: {}, auth: null });
    expect(WEBHOOK_FORM.changed(values)).toEqual([]);
  });

  it("reads a saved pointer back, and clears it when switched to the step's own URL", () => {
    const pointer = { webhook_id: "wh1", url: null, method: "POST", headers: {}, auth: null, fields: {}, delivery: "instant" };
    const read = WEBHOOK_FORM.fromConfig(pointer);
    expect(read.sendTo).toBe("wh1");
    expect(WEBHOOK_FORM.unreadable!(pointer)).toEqual([]);
    const own = { ...read, sendTo: OWN_URL, url: "https://own.example.com/hook" };
    expect(WEBHOOK_FORM.toConfig(own, pointer)).toMatchObject({ webhook_id: null, url: "https://own.example.com/hook" });
    expect(WEBHOOK_FORM.fromConfig(SAVED).sendTo).toBe(OWN_URL);
  });
});

describe("a saved webhook step", () => {
  it("saves untouched a step the CLI saved with headers the form wouldn't take", () => {
    // Names with a space, the same name in two cases, an Authorization header
    // with no auth: the server took them, so left as they are they go back
    // as they came.
    const cli = {
      ...SAVED,
      auth: null,
      headers: { authorization: MASKED, "X Team": MASKED, "x-team": MASKED, "X-TEAM": MASKED },
    };
    const values = WEBHOOK_FORM.fromConfig(cli);
    expect(values.auth.kind).toBe(AUTH_KIND.NONE);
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
    expect(values.auth).toMatchObject({ kind: AUTH_KIND.BEARER, token: MASKED });
    expect(values.headers.map((row) => row.name)).toEqual(["X-Team"]);
    expect(WEBHOOK_FORM.check(values)).toEqual({ required: [], problems: {} });
    expect(WEBHOOK_FORM.toConfig(values, SAVED)).toEqual({ ...SAVED, webhook_id: null });
  });

  it("clears the auth when No auth is picked", () => {
    const values = WEBHOOK_FORM.fromConfig(SAVED);
    const none = { ...values, auth: { ...values.auth, kind: AUTH_KIND.NONE } };
    expect(WEBHOOK_FORM.toConfig(none, SAVED).auth).toBeNull();
  });

  it("asks for a new secret when the kind changes (the saved one is the old kind's)", () => {
    const values = WEBHOOK_FORM.fromConfig(SAVED);
    const basic = { ...values, auth: { ...values.auth, kind: AUTH_KIND.BASIC, username: "ops" } };
    expect(WEBHOOK_FORM.check(basic).required).toEqual([AUTH_PATH.PASSWORD]);
  });

  it("flags a saved Authorization header, even left as it was, once the auth sends that header", () => {
    const cli = { ...SAVED, auth: null, headers: { authorization: MASKED } };
    const values = WEBHOOK_FORM.fromConfig(cli);
    const bearer = { ...values, auth: auth({ kind: AUTH_KIND.BEARER, token: "tok" }) };
    expect(WEBHOOK_FORM.check(bearer).problems).toEqual({
      [headerPath(0, HEADER_PART.NAME)]: "Remove this header, or set Authentication to No auth.",
    });
    // A key in its own header leaves it alone; one named like it doesn't.
    const key = (header: string) => ({ ...values, auth: auth({ kind: AUTH_KIND.API_KEY, header, key: "k" }) });
    expect(WEBHOOK_FORM.check(key("X-API-Key")).problems).toEqual({});
    expect(Object.keys(WEBHOOK_FORM.check(key("Authorization")).problems)).toEqual([headerPath(0, HEADER_PART.NAME)]);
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

  it("asks each header for a name the server takes, one of a kind, and a value", () => {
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

  it("lands a refusal of an auth box under it, and one keyed by a header on that header", () => {
    const body = { config: { "auth.basic.username": ["has a colon"], "headers.X-Team": ["bad"] } };
    const { fields, other } = stepFieldErrors(fieldErrors(body), WEBHOOK_FORM.fields, WEBHOOK_FORM.maps);
    expect(other).toBeNull();
    expect(fields[AUTH_PATH.USERNAME]).toBe("has a colon");
    expect(savedEntryError(fields, WEBHOOK_FIELD.HEADERS, "X-Team")).toBe("bad");
  });

  it("clears only the auth's messages when the auth is typed in", () => {
    const errors = { [AUTH_PATH.TOKEN]: "too long", "headers.X-Team": "bad" };
    const before = WEBHOOK_FORM.fromConfig(SAVED);
    const edited = editedFields(WEBHOOK_FORM, before, { ...before, auth: { ...before.auth, token: "new" } });
    expect(withoutEdited(errors, edited)).toEqual({ "headers.X-Team": "bad" });
  });
});

describe("the auth and headers as sent", () => {
  it("asks for a real secret where no saved one of that kind stands behind the masked stand-in", () => {
    const bearer = auth({ kind: AUTH_KIND.BEARER, token: MASKED });
    expect(WEBHOOK_FORM.check(filled({ auth: bearer })).problems).toEqual({ [AUTH_PATH.TOKEN]: "Use a value other than ***." });
    const saved = WEBHOOK_FORM.fromConfig(SAVED);
    expect(WEBHOOK_FORM.check(saved).problems).toEqual({});
    const basic = { ...saved, auth: { ...saved.auth, kind: AUTH_KIND.BASIC, username: "ops", password: MASKED } };
    expect(WEBHOOK_FORM.check(basic).problems).toEqual({ [AUTH_PATH.PASSWORD]: "Use a value other than ***." });
  });

  it("asks for a saved secret again when the URL moves to another host or to plain http", () => {
    const saved = WEBHOOK_FORM.fromConfig({ ...SAVED, headers: { "X-Team": MASKED } });
    const moved = { ...saved, url: "https://elsewhere.example.net/in" };
    expect(WEBHOOK_FORM.check(moved).problems).toEqual({
      [AUTH_PATH.TOKEN]: "The URL changed where it sends: enter the token again.",
      [headerPath(0, HEADER_PART.VALUE)]: "The URL changed where it sends: enter its value again.",
    });
    // The same host over plain http is somewhere else too.
    expect(Object.keys(WEBHOOK_FORM.check({ ...saved, url: "http://hooks.example.com/in" }).problems)).toContain(AUTH_PATH.TOKEN);
    // Another path on the same host, or the secrets typed again: fine.
    expect(WEBHOOK_FORM.check({ ...saved, url: "https://hooks.example.com/other" }).problems).toEqual({});
    const retyped = {
      ...moved,
      auth: { ...moved.auth, token: "new" },
      headers: moved.headers.map((row) => ({ ...row, value: "h" })),
    };
    expect(WEBHOOK_FORM.check(retyped).problems).toEqual({});
  });

  it("refuses what a header can't carry as it is, and a token pasted with Bearer", () => {
    const problems = (values: Partial<WebhookValues["auth"]>) => WEBHOOK_FORM.check(filled({ auth: auth(values) })).problems;
    expect(problems({ kind: AUTH_KIND.BEARER, token: "Bearer tok" })).toEqual({
      [AUTH_PATH.TOKEN]: 'Remove "Bearer" from the token.',
    });
    const plain = "Use plain letters, digits and symbols, no accents or emoji.";
    expect(problems({ kind: AUTH_KIND.BEARER, token: "tökén" })).toEqual({ [AUTH_PATH.TOKEN]: plain });
    expect(problems({ kind: AUTH_KIND.API_KEY, header: "X-Key", key: "clé" })).toEqual({ [AUTH_PATH.KEY]: plain });
    // Basic is encoded, so any text goes.
    expect(problems({ kind: AUTH_KIND.BASIC, username: "öps", password: "pä" })).toEqual({});
  });

  it("sends a password as typed, spaces and all, and a token trimmed", () => {
    const sent = (values: Partial<WebhookValues["auth"]>) => WEBHOOK_FORM.toConfig(filled({ auth: auth(values) })).auth;
    expect(sent({ kind: AUTH_KIND.BASIC, username: " ops ", password: " pw " })).toEqual({
      kind: "basic",
      username: "ops",
      password: " pw ",
    });
    expect(sent({ kind: AUTH_KIND.BEARER, token: ` ${MASKED} ` })).toEqual({ kind: "bearer", token: MASKED });
  });

  it("refuses an API key header that shapes the request itself", () => {
    const check = WEBHOOK_FORM.check(filled({ auth: auth({ kind: AUTH_KIND.API_KEY, header: "Content-Length", key: "k" }) }));
    expect(check.problems).toEqual({ [AUTH_PATH.HEADER]: "Use another header: Content-Length can't be used." });
  });

  it("asks the picked kind for its boxes, as the server does", () => {
    expect(WEBHOOK_FORM.check(filled({ auth: auth({ kind: AUTH_KIND.BEARER }) })).required).toEqual([AUTH_PATH.TOKEN]);
    const basic = WEBHOOK_FORM.check(filled({ auth: auth({ kind: AUTH_KIND.BASIC, username: "a:b", password: "p" }) }));
    expect(basic.problems).toEqual({ [AUTH_PATH.USERNAME]: "Use a username without a colon." });
    const key = WEBHOOK_FORM.check(filled({ auth: auth({ kind: AUTH_KIND.API_KEY, header: "X Key", key: "k\nX: 1" }) }));
    expect(key.problems).toEqual({
      [AUTH_PATH.HEADER]: "Use a name without spaces or marks like : / ( ).",
      [AUTH_PATH.KEY]: "Use one line, with no line breaks.",
    });
  });

  it("trims a header's value, but sends a kept one masked", () => {
    const sent = WEBHOOK_FORM.toConfig(filled({ headers: [headerRow("X-A", " tok "), headerRow("X-B", MASKED, "X-B")] }));
    expect(sent.headers).toEqual({ "X-A": "tok", "X-B": MASKED });
  });

  it("asks a new header for its real value, not the masked stand-in", () => {
    expect(WEBHOOK_FORM.check(filled({ headers: [headerRow("X-A", MASKED)] })).problems).toEqual({
      [headerPath(0, HEADER_PART.VALUE)]: "Use a value other than ***.",
    });
  });

  it("opens Advanced for the method and the headers, not the auth", () => {
    expect(targetAdvancedError({ [AUTH_PATH.TOKEN]: "too long" })).toBe(false);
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
      auth: { kind: "oauth2", token: MASKED },
      fields: { who: { step: "s1" } },
    };
    expect(WEBHOOK_FORM.unreadable?.(newer)).toEqual(["Delivery", "What it sends", "Method", "Authentication", "Headers"]);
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
