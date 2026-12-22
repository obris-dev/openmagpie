"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Button, ThemedLogo } from "@magpie/ui";
import { webRoutes, withNext } from "@magpie/api-utils";
import { AuthFooter } from "@/app/(auth)/_components/auth-footer";

/** Sign-up on a server that takes no new accounts (`ACCOUNTS_SIGNUP=first`,
 * once it has its owner): it says so, with the way to sign in, instead of a
 * form the server would refuse. */
export function SignupClosed() {
  const router = useRouter();
  const next = useSearchParams().get("next");
  return (
    <div className="flex min-h-dvh flex-1 flex-col justify-center py-12 sm:px-6 lg:px-8">
      <div className="sm:mx-auto sm:w-full sm:max-w-md">
        <div className="flex justify-center">
          <ThemedLogo height={52} />
        </div>
        <h2 className="mt-6 text-center text-2xl leading-9 font-bold tracking-tight text-ink dark:text-paper">
          Sign-up is closed
        </h2>
      </div>
      <div className="mt-10 sm:mx-auto sm:w-full sm:max-w-[480px]">
        <div className="bg-paper px-6 py-12 shadow sm:rounded-lg sm:px-12 dark:bg-ink-soft">
          <p className="text-sm text-ink/80 dark:text-paper/80">
            This server takes no new accounts. Ask whoever runs it for one.
          </p>
          <div className="mt-6">
            <Button fullWidth onClick={() => router.push(withNext(webRoutes.login, next))}>
              Sign in
            </Button>
          </div>
        </div>
      </div>
      <AuthFooter />
    </div>
  );
}
