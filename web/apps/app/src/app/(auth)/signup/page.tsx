import type { Metadata } from "next";
import { connection } from "next/server";
import { getInstanceInfo } from "@magpie/api-utils";
import { SignupForm } from "./_components/signup-form";

export const metadata: Metadata = {
  title: "Sign up | OpenMagpie",
};

/** Sign-up, or, on a server that takes no more accounts (a self-hosted
 * install that has its owner), that it's closed. The server refuses either
 * way; this only says so before anyone types. */
export default async function SignupPage() {
  // Read per request, never at build: the server's answer changes.
  await connection();
  const instance = await getInstanceInfo();
  return <SignupForm signupOpen={instance?.signup_open ?? true} />;
}
