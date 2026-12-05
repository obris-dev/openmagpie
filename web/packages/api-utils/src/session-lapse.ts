// A server read refused by the API (the access cookie lapsed, it lives an
// hour) throws an error carrying this digest. Next keeps a thrown error's own
// digest in production while hiding its message, so the app's error boundary
// can tell "resume the session and retry" from "the API failed". Kept out of
// the server-only module so the (client) boundary can import it.
export const SESSION_LAPSED_DIGEST = "magpie-session-lapsed";

/** True for the error a server read throws when its session was refused. */
export function isSessionLapsed(error: { digest?: string }): boolean {
  return error.digest === SESSION_LAPSED_DIGEST;
}
