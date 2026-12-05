// Autocapture masking class: mark any element whose text could be sensitive
// (account email, IP, hostname) so posthog's autocapture ignores it. A shared
// constant because a typo silently re-enables capture of that data. Its own
// module so components in the main barrel can use it without pulling in
// analytics.tsx (and next/navigation).
export const PH_NO_CAPTURE_CLASS = "ph-no-capture";
