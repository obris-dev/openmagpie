// An OpenBower signal's columns as the app shows them: type names, what a
// Refresh found, OpenBower not answering.
import { describe, expect, it } from "vitest";

import { OPENBOWER_DOWN, columnTypeLabel, footerOf, refreshOutcome } from "./signal-columns";

describe("a signal's columns", () => {
  it("says OpenBower didn't answer for the server's 502, and anything else as it was said", () => {
    // FAILS (the general "Something went wrong") without the 502's own line.
    expect(footerOf({ httpStatus: 502 }, "Something went wrong.")).toBe(OPENBOWER_DOWN);
    expect(footerOf({ httpStatus: 500 }, "Something went wrong.")).toBe("Something went wrong.");
    expect(footerOf({}, "Could not reach the server.")).toBe("Could not reach the server.");
  });

  it("says what a refresh found: up to date, or how many columns changed", () => {
    const company = { key: "c1", label: "Company", type: "text" };
    expect(refreshOutcome([company], [company])).toBe("Columns are up to date.");
    expect(refreshOutcome([company], [{ ...company, label: "Firm" }])).toBe("1 column changed.");
    expect(refreshOutcome([company], [{ key: "c2", label: "Role", type: "text" }])).toBe("2 columns changed.");
  });

  it("names OpenBower's column types, and one it adds later as OpenBower says it", () => {
    expect(columnTypeLabel("url")).toBe("URL");
    expect(columnTypeLabel("rating")).toBe("rating");
  });
});
