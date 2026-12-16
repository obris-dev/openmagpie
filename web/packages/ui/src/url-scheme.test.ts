import { describe, expect, it } from "vitest";

import { URL_SCHEME, joinUrl, schemeOf, splitUrl } from "./url-scheme";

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
});
