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
  return <LoginForm signupOpen={instance?.signup_open ?? true} />;
}
