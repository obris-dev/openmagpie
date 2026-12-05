import type { FC } from "react";
import { WaitlistWelcome } from "./waitlist-welcome";

// Registry the server renders by name. Keys are the `template` values the core
// EmailService sends (the cross-service contract — see
// apps/core/waitlist/services/waitlist.py). `earlyAccessInvite` lands here when
// the invite flow is built. FC<never> holds templates of any prop shape; the
// server renders them with unvalidated request props (getTemplate in
// server.ts is the one place that widening is stated).
export const emailTemplates: Record<string, FC<never>> = {
  waitlistWelcome: WaitlistWelcome,
};
