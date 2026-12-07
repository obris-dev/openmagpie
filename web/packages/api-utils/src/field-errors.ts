// A refused write's field messages, for a form to put under its fields.

/** The first message for each field a 400 names, keyed by one dotted path:
 * DRF's `{name: ["..."]}` and nested `{data: {retention_days: ["..."]}}`, and
 * the server's flat Pydantic keys (`{sources: {"[0].spec.rss.url": [...]}}`),
 * become `name`, `data.retention_days`, `sources[0].spec.rss.url`. A
 * top-level `detail` / `error` is the refusal's message, not a field. */
export function fieldErrors(body: unknown): Record<string, string> {
  const out: Record<string, string> = {};
  if (!isRecord(body)) return out;
  for (const [key, value] of Object.entries(body)) {
    if (key === "detail" || key === "error") continue;
    collect(value, key, out);
  }
  return out;
}

function collect(value: unknown, path: string, out: Record<string, string>): void {
  if (typeof value === "string") {
    out[path] ??= value;
    return;
  }
  if (Array.isArray(value)) {
    value.forEach((item, index) => collect(item, typeof item === "string" ? path : `${path}[${index}]`, out));
    return;
  }
  if (isRecord(value)) {
    for (const [key, child] of Object.entries(value)) collect(child, key.startsWith("[") ? `${path}${key}` : `${path}.${key}`, out);
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}
