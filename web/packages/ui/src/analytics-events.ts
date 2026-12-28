import { captureEvent } from "./posthog-client";

// Custom event names, a contract with PostHog dashboards, so they live in one
// typed place. PostHog-reserved names ($pageview, etc.) go through capture
// directly and never through track(). Kept apart from analytics.tsx (no
// next/navigation) so components in the main barrel can track.
export const ANALYTICS_EVENT = {
  // The install command was copied; `placement` says where.
  INSTALL_COMMAND_COPIED: "install_command_copied",
} as const;
export type AnalyticsEvent =
  (typeof ANALYTICS_EVENT)[keyof typeof ANALYTICS_EVENT];

// Where an install command was copied from: the website's hero or closing
// section, or a hosted deployment's self-host page.
export const INSTALL_COMMAND_PLACEMENT = {
  HERO: "hero",
  CTA: "cta",
  SELF_HOST: "self_host",
} as const;
export type InstallCommandPlacement =
  (typeof INSTALL_COMMAND_PLACEMENT)[keyof typeof INSTALL_COMMAND_PLACEMENT];

// Fire-and-forget over the async client, so callers don't await analytics.
export function track(
  event: AnalyticsEvent,
  properties?: Record<string, unknown>,
): void {
  void captureEvent(event, properties);
}
