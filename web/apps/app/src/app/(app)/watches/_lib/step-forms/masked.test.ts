import { readFileSync } from "node:fs";

import { describe, expect, it } from "vitest";

import { MASKED, isMaskedUrl } from ".";

/** The server's masking, read off disk: the masked stand-in isn't in the
 * contract. */
const SECRETS = new URL(
  "../../../../../../../../../packages/openmagpie-schema/src/openmagpie_schema/watch_actions/_secrets.py",
  import.meta.url,
);

describe("a saved secret as it comes back", () => {
  it("is masked the way the server masks it", () => {
    const sentinel = /^REDACTED = "(.*)"$/m.exec(readFileSync(SECRETS, "utf8"))?.[1];
    expect(sentinel).toBe(MASKED);
  });

  it("reads a URL as masked in both of the server's forms", () => {
    expect(isMaskedUrl("https://hooks.example.com/***")).toBe(true);
    expect(isMaskedUrl(MASKED)).toBe(true);
    expect(isMaskedUrl("https://hooks.example.com/in")).toBe(false);
  });
});
