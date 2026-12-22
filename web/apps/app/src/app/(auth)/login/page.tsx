import type { Metadata } from "next";
import { connection } from "next/server";
import { getInstanceInfo } from "@magpie/api-utils";
import { LoginForm } from "./_components/login-form";

export const metadata: Metadata = {
  title: "Sign in | OpenMagpie",
};

/** Sign-in, offering "Create account" only while the server takes one (a
 * self-hosted install closes sign-up once it has its owner). An unreachable
 * server reads as open, as before `signup_open` existed. */
export default async function LoginPage() {
  // Read per request, never at build: the server's answer changes.
  await connection();
  const instance = await getInstanceInfo();
  // Closed only when the server says so; one that couldn't tell (null) or
  // didn't answer shows sign-up, which the server still refuses if closed.
  return <LoginForm signupOpen={instance?.signup_open !== false} />;
}
