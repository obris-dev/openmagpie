import { NextRequest } from "next/server";
import type { InstanceInfo } from "@magpie/schema";
import { afterEach, describe, expect, it, vi } from "vitest";

const instance = vi.hoisted(() => ({ info: null as InstanceInfo | null }));

vi.mock("@magpie/api-utils", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@magpie/api-utils")>()),
  getInstanceInfo: async () => instance.info,
}));

const { middleware } = await import("./middleware");

const SELF_HOSTED: InstanceInfo = { deployment: "self_hosted", signup_open: true, first_account: false };

async function visit(path: string, cookie?: string) {
  const headers = cookie ? { cookie } : undefined;
  const response = await middleware(new NextRequest(new URL(path, "http://192.168.1.50"), { headers }));
  return { location: response.headers.get("location"), rewrite: response.headers.get("x-middleware-rewrite") };
}

afterEach(() => {
  instance.info = null;
});

describe("the page gate", () => {
  it("sends a signed-out visitor to sign-in", async () => {
    instance.info = SELF_HOSTED;
    expect((await visit("/feeds?x=1")).location).toBe("http://192.168.1.50/login?next=%2Ffeeds%3Fx%3D1");
  });

  it("sends the first visitor of a server with no account yet to sign-up, sign-in included", async () => {
    instance.info = { ...SELF_HOSTED, first_account: true };
    expect((await visit("/feeds")).location).toBe("http://192.168.1.50/signup?next=%2Ffeeds");
    expect((await visit("/")).location).toBe("http://192.168.1.50/signup?next=%2F");
    expect((await visit("/login")).location).toBe("http://192.168.1.50/signup");
    // Sign-up itself is open to them.
    expect((await visit("/signup")).location).toBeNull();
  });

  it("leaves sign-in alone on a server that has accounts", async () => {
    instance.info = SELF_HOSTED;
    expect((await visit("/login")).location).toBeNull();
  });

  it("carries where the visitor was going from sign-in to sign-up", async () => {
    instance.info = { ...SELF_HOSTED, first_account: true };
    expect((await visit("/login?next=%2Ffeeds")).location).toBe("http://192.168.1.50/signup?next=%2Ffeeds");
  });

  it("keeps the sign-in gate when the server couldn't tell whether it has an account", async () => {
    instance.info = { ...SELF_HOSTED, signup_open: null, first_account: null };
    expect((await visit("/feeds")).location).toBe("http://192.168.1.50/login?next=%2Ffeeds");
    expect((await visit("/login")).location).toBeNull();
  });

  it("lets a signed-in visitor through", async () => {
    instance.info = { ...SELF_HOSTED, first_account: true };
    expect((await visit("/feeds", "auth_session=1")).location).toBeNull();
  });

  it("reads an unreachable server as self-hosted, with accounts", async () => {
    expect((await visit("/feeds")).location).toBe("http://192.168.1.50/login?next=%2Ffeeds");
  });

  it("shows the self-host page for every path on the hosted site, sign-in included", async () => {
    instance.info = { ...SELF_HOSTED, deployment: "hosted" };
    expect((await visit("/feeds")).rewrite).toBe("http://192.168.1.50/self-host");
    instance.info = { ...SELF_HOSTED, deployment: "hosted", first_account: true };
    expect((await visit("/login")).rewrite).toBe("http://192.168.1.50/self-host");
  });
});
