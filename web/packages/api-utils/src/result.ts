// The outcome of an API call as callers branch on it, shared by the request
// funnel (ApiResult) and the server-side /me (MeResult).
export const RESULT = {
  OK: "ok",
  // The session is over: a 401/403 that a refresh could not resume.
  UNAUTHENTICATED: "unauthenticated",
  ERROR: "error",
  // A server-side read whose resource doesn't exist (a 404): the page renders
  // notFound(). Only server fetches produce it; the client funnel can't tell.
  MISSING: "missing",
} as const;
