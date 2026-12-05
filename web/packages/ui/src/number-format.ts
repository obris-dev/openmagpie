// How a count reads ("1,093"). Pinned to one locale like the time formats: a
// count rendered on the server (Node's default locale) and again in the browser
// (the reader's) must come out the same, or hydration fails ("1,093" vs "1.093").
const COUNT = new Intl.NumberFormat("en-US");

/** A count with thousands separators, the same on the server and the client. */
export function formatCount(n: number): string {
  return COUNT.format(n);
}
