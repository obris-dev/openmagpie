import { DeploymentModeSchema, InstanceInfoSchema, type InstanceInfo } from "@magpie/schema";

import { fetchJson } from "./request";
import { apiRoutes } from "./routes";

// The mode is operator config, so one lookup per worker per window is enough; a
// changed mode shows within it.
const INSTANCE_CACHE_MS = 60_000;
// Bounds the request that pays for a cache miss when the API hangs instead of
// refusing.
const INSTANCE_TIMEOUT_MS = 2_000;

let cached: { info: InstanceInfo | null; expiresAt: number } | null = null;

/** The server's public instance facts, held in module memory for
 * INSTANCE_CACHE_MS. Null when the API is unreachable, slow, or off contract;
 * a null is not cached, so the next request asks again. */
export async function getInstanceInfo(): Promise<InstanceInfo | null> {
  if (cached && cached.expiresAt > Date.now()) return cached.info;
  const fetched = await fetchJson(apiRoutes.instance, {
    cache: "no-store",
    signal: AbortSignal.timeout(INSTANCE_TIMEOUT_MS),
  });
  if (!fetched?.res.ok) return null;
  const parsed = InstanceInfoSchema.safeParse(fetched.body);
  if (!parsed.success) return null;
  cached = { info: parsed.data, expiresAt: Date.now() + INSTANCE_CACHE_MS };
  return parsed.data;
}

/** Mirrors `DeploymentMode.is_hosted` (openmagpie_schema.instance), so callers
 * branch on the mode without comparing its raw value. */
export function isHosted(instance: InstanceInfo | null): boolean {
  return instance?.deployment === DeploymentModeSchema.enum.hosted;
}
