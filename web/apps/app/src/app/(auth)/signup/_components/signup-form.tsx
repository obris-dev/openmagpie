"use client";

import { useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { Button, Input, Label, PasswordInput, ThemedLogo, fieldMessageId } from "@magpie/ui";
import { authActions, safeNext, webRoutes, withNext } from "@magpie/api-utils";
import { useAuthStore } from "@magpie/auth";
import { AuthFooter } from "@/app/(auth)/_components/auth-footer";
import { authRefusal, missingFields, type AuthRefusal } from "@/app/(auth)/_lib/auth-refusal";
import { FieldError } from "@/app/(auth)/_components/field-error";

const MIN_PASSWORD = 8;

/** `signupOpen`: whether the server takes a new account; when it doesn't (a
 * self-hosted install that has its owner), the page says so instead of
 * offering a form the server would refuse. */
export function SignupForm({ signupOpen }: { signupOpen: boolean }) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const next = searchParams.get("next");
  const setUser = useAuthStore((s) => s.setUser);

  const [email, setEmail] = useState("");
  const [password1, setPassword1] = useState("");
  const [password2, setPassword2] = useState("");
  const [passwordError, setPasswordError] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState("");
  // What's wrong under each field: Required, or what the server refused (a
  // common password, an address that isn't one, one already in use); typing
  // in a field clears its own.
  const [refused, setRefused] = useState<AuthRefusal["fields"]>({});

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setIsSubmitting(true);
    setError("");
    setPasswordError("");
    setRefused({});

    const missing = missingFields({ email, password: password1 });
    if (missing.email || missing.password) {
      setRefused(missing);
      document.getElementById(missing.email ? "email" : "password1")?.focus();
      setIsSubmitting(false);
      return;
    }

    if (password1 !== password2) {
      setPasswordError("Passwords do not match.");
      setIsSubmitting(false);
      return;
    }

    try {
      const result = await authActions.signup({ email, password: password1 });
      setUser(result.user);
      router.push(safeNext(next));
    } catch (err) {
      const refusal = authRefusal(err);
      setRefused(refusal.fields);
      setError(refusal.footer);
    } finally {
      setIsSubmitting(false);
    }
  }

  if (!signupOpen) {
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

  return (
    <div className="flex min-h-dvh flex-1 flex-col justify-center py-12 sm:px-6 lg:px-8">
      <div className="sm:mx-auto sm:w-full sm:max-w-md">
        <div className="flex justify-center">
          <ThemedLogo height={52} />
        </div>
        <h2 className="mt-6 text-center text-2xl leading-9 font-bold tracking-tight text-ink dark:text-paper">
          Create your account
        </h2>
      </div>

      <div className="mt-10 sm:mx-auto sm:w-full sm:max-w-[480px]">
        <div className="bg-paper px-6 py-12 shadow sm:rounded-lg sm:px-12 dark:bg-ink-soft">
          {error && (
            <div
              role="alert"
              className="mb-6 rounded-md bg-red-50 p-4 text-sm text-red-700 dark:bg-red-950 dark:text-red-300"
            >
              {error}
            </div>
          )}

          <form className="space-y-6" onSubmit={handleSubmit} noValidate>
            <div>
              <Label htmlFor="email">Email address</Label>
              <div className="mt-2">
                <Input
                  id="email"
                  name="email"
                  type="email"
                  autoComplete="email"
                  required
                  invalid={Boolean(refused.email)}
                  aria-describedby={refused.email ? fieldMessageId("email") : undefined}
                  value={email}
                  onChange={(e) => {
                    setEmail(e.target.value);
                    setRefused((shown) => ({ ...shown, email: undefined }));
                  }}
                />
              </div>
              <FieldError htmlFor="email" message={refused.email} />
            </div>

            <div>
              <Label htmlFor="password1">Password</Label>
              <div className="mt-2">
                <PasswordInput
                  id="password1"
                  name="password1"
                  autoComplete="new-password"
                  required
                  minLength={MIN_PASSWORD}
                  invalid={Boolean(refused.password)}
                  aria-describedby={refused.password ? fieldMessageId("password1") : undefined}
                  value={password1}
                  onChange={(e) => {
                    setPassword1(e.target.value);
                    setRefused((shown) => ({ ...shown, password: undefined }));
                  }}
                />
              </div>
              <FieldError htmlFor="password1" message={refused.password} />
            </div>

            <div>
              <Label htmlFor="password2">Confirm password</Label>
              <div className="mt-2">
                <PasswordInput
                  id="password2"
                  name="password2"
                  autoComplete="new-password"
                  required
                  minLength={MIN_PASSWORD}
                  invalid={Boolean(passwordError)}
                  aria-describedby={passwordError ? fieldMessageId("password2") : undefined}
                  value={password2}
                  onChange={(e) => setPassword2(e.target.value)}
                />
              </div>
              <FieldError htmlFor="password2" message={passwordError} />
            </div>

            <div>
              <Button type="submit" fullWidth loading={isSubmitting}>
                {isSubmitting ? "Creating account…" : "Create account"}
              </Button>
            </div>
          </form>

          <div className="mt-6">
            <div className="relative">
              <div className="absolute inset-0 flex items-center">
                <div className="w-full border-t border-ink/15 dark:border-paper/15" />
              </div>
              <div className="relative flex justify-center text-sm leading-6">
                <span className="bg-paper px-6 text-ink/60 dark:bg-ink-soft dark:text-paper/60">
                  Already have an account?
                </span>
              </div>
            </div>

            <div className="mt-6">
              <Button
                variant="secondary"
                fullWidth
                onClick={() => router.push(withNext(webRoutes.login, next))}
              >
                Sign in instead
              </Button>
            </div>
          </div>
        </div>
      </div>

      <AuthFooter />
    </div>
  );
}
