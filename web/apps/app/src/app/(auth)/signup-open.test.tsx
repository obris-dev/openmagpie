import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
  useSearchParams: () => new URLSearchParams(),
}));
vi.mock("@magpie/auth", () => ({ useAuthStore: () => vi.fn() }));

const { LoginForm } = await import("./login/_components/login-form");
const { SignupClosed } = await import("./signup/_components/signup-closed");

describe("sign-in and sign-up on a server that takes no new accounts", () => {
  it("offers Create account only while sign-up is open", () => {
    expect(renderToStaticMarkup(<LoginForm signupOpen />)).toContain("Create account");
    expect(renderToStaticMarkup(<LoginForm signupOpen={false} />)).not.toContain("Create account");
  });

  it("says sign-up is closed, with the way to sign in and no form", () => {
    const page = renderToStaticMarkup(<SignupClosed />);
    expect(page).toContain("Sign-up is closed");
    expect(page).toContain("Ask whoever runs it for one.");
    expect(page).toContain("Sign in");
    expect(page).not.toContain("<form");
  });
});
