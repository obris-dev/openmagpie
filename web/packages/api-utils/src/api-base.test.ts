import { afterEach, describe, expect, it, vi } from "vitest";

import { SAME_ORIGIN_API, buildApiFetchUrl, buildApiUrl, resolveApiBase } from "./routes";

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
});

describe("the API base", () => {
  it("is the API's own origin when one is built in", () => {
    vi.stubEnv("NEXT_PUBLIC_API_URL", "https://api.example.com/");
    expect(resolveApiBase()).toBe("https://api.example.com");
    expect(buildApiUrl("/v1/me")).toBe("https://api.example.com/v1/me");
  });

  it("is the page's own origin for a self-hosted install (NEXT_PUBLIC_API_URL=/)", () => {
    vi.stubEnv("NEXT_PUBLIC_API_URL", SAME_ORIGIN_API);
    // The shipped case: a production build.
    vi.stubEnv("NODE_ENV", "production");
    expect(resolveApiBase()).toBe("");
    expect(buildApiUrl("/v1/me")).toBe("/v1/me");
    // In the browser, the request funnel calls the same relative path.
    vi.stubGlobal("window", {});
    expect(buildApiFetchUrl("/v1/me")).toBe("/v1/me");
  });

  it("reaches the API through API_INTERNAL_URL on the server, which a same-origin build requires", () => {
    vi.stubEnv("NEXT_PUBLIC_API_URL", SAME_ORIGIN_API);
    vi.stubEnv("API_INTERNAL_URL", "http://core:8000");
    expect(buildApiFetchUrl("/v1/me")).toBe("http://core:8000/v1/me");
    vi.stubEnv("API_INTERNAL_URL", "");
    expect(() => buildApiFetchUrl("/v1/me")).toThrow(/API_INTERNAL_URL is required/);
  });

  it("refuses a production build with no API address", () => {
    vi.stubEnv("NEXT_PUBLIC_API_URL", "");
    vi.stubEnv("NODE_ENV", "production");
    expect(() => resolveApiBase()).toThrow(/NEXT_PUBLIC_API_URL is required/);
  });
});
