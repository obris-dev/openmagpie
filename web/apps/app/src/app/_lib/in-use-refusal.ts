import {
  ResourceInUseCodeSchema,
  ResourceUsedByResponseSchema,
  type ActionResourceKind,
  type ResourceInUseCode,
  type ResourceUsedByResponse,
} from "@magpie/schema";

/** The code `kind`'s refused delete answers with, as the contract lists them
 * (a kind with no code throws: the contract and this web disagree). */
export function inUseCodeOf(kind: ActionResourceKind): ResourceInUseCode {
  return ResourceInUseCodeSchema.parse(`${kind}_in_use`);
}

/** A delete's refusal body as `kind`'s in-use refusal, matched by its code as
 * every client does: its Used by, with at least one watch (a refusal means
 * one, whatever the body counts); null for any other body, another kind's
 * refusal included. An older server's body, without its resource kind, reads
 * the same. */
export function inUseRefusalOf(body: unknown, kind: ActionResourceKind): ResourceUsedByResponse | null {
  const code = typeof body === "object" && body !== null && "error" in body ? body.error : null;
  if (code !== inUseCodeOf(kind)) return null;
  const used = ResourceUsedByResponseSchema.safeParse(body);
  if (!used.success) return null;
  const watches = used.data.watches ?? [];
  return { ...used.data, watches, watch_count: Math.max(used.data.watch_count ?? 0, watches.length, 1) };
}
