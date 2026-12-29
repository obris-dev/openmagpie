import { describe, expect, it } from "vitest";

import { URL_SCHEME, joinUrl, schemeOf, splitUrl, urlPartsOf } from "./url-scheme";

describe("a URL's scheme and the rest", () => {
  it("moves a typed, pasted or saved scheme out of the text, in any case", () => {
    expect(splitUrl("https://hooks.example.com/in")).toEqual({ scheme: URL_SCHEME.HTTPS, rest: "hooks.example.com/in" });
    expect(splitUrl(" HTTP://intranet.example.com")).toEqual({ scheme: URL_SCHEME.HTTP, rest: "intranet.example.com" });
    expect(schemeOf("ftp://x")).toBeNull();
  });

  it("keeps the scheme it was given when the text names none", () => {
    expect(splitUrl("hooks.example.com", URL_SCHEME.HTTP)).toEqual({ scheme: URL_SCHEME.HTTP, rest: "hooks.example.com" });
    expect(splitUrl("hooks.example.com")).toEqual({ scheme: URL_SCHEME.HTTPS, rest: "hooks.example.com" });
  });

  it("joins them, and reads as empty while the rest is", () => {
    expect(joinUrl(URL_SCHEME.HTTPS, " hooks.example.com/in ")).toBe("https://hooks.example.com/in");
    expect(joinUrl(URL_SCHEME.HTTP, "  ")).toBe("");
  });

  it("splits the rest of a URL into its host, port and path", () => {
    expect(urlPartsOf("192.168.1.51:11434/v1?x=1")).toEqual({ host: "192.168.1.51", port: "11434", path: "/v1" });
    expect(urlPartsOf("[::1]:8000/v1")).toEqual({ host: "[::1]", port: "8000", path: "/v1" });
    // A sign-in and a trailing dot aren't the host; nothing typed, or an open bracket, is none.
    expect(urlPartsOf("user:pw@API.example.com./v1").host).toBe("api.example.com");
    expect(urlPartsOf("Ollama.Internal.").host).toBe("ollama.internal");
    expect(urlPartsOf("").host).toBe("");
    expect(urlPartsOf("[::1").host).toBe("");
  });
});
