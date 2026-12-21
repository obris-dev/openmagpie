import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { NamedItemList, NamedValueList, RunValues } from "./named-list";

const values = (n: number) => Array.from({ length: n }, (_, i) => ({ name: `f${i}`, value: `v${i}` }));

// Several expand buttons in one drawer (or one list of rows) read the same on
// screen; each is named for a screen reader by what it opens.
describe("expand buttons' names", () => {
  it("names Show all by its list, and points at it", () => {
    const html = renderToStaticMarkup(createElement(NamedValueList, { values: values(6), label: "What it delivered" }));
    expect(html).toContain('Show all 6<span class="sr-only"> of What it delivered</span>');
    const listId = /<dl id="([^"]+)"/.exec(html)?.[1];
    expect(listId).toBeTruthy();
    expect(html).toContain(`aria-controls="${listId}"`);
  });

  it("names a setting's Show all by the setting", () => {
    const items = values(6).map(({ name }) => ({ name, detail: "d" }));
    const html = renderToStaticMarkup(createElement(NamedItemList, { items, label: "Fields" }));
    expect(html).toContain('<span class="sr-only"> of Fields</span>');
  });

  it("names a row's +N more by its post", () => {
    const html = renderToStaticMarkup(createElement(RunValues, { values: values(6), label: "A post" }));
    expect(html).toContain('+2 more<span class="sr-only"> of A post</span>');
  });
});
