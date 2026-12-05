// The outcome of an API call as callers branch on it, shared by the request
// funnel (ApiResult) and the server-side /me (MeResult).
export const RESULT = {
  OK: "ok",
  // The session is over: a 401/403 that a refresh could not resume.
  UNAUTHENTICATED: "unauthenticated",
  ERROR: "error",
} as const;
