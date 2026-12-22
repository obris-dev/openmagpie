import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));

/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // The self-hosted image (Dockerfile here) runs the self-contained server
  // `next build` emits (server.js plus the traced node_modules), not a
  // workspace install. The tracing root is pinned to the pnpm workspace,
  // where the lock and the .pnpm store live, so a stray lockfile above the
  // checkout can't re-root the trace. The Workers build (OpenNext) builds
  // from the same output.
  output: "standalone",
  outputFileTracingRoot: path.join(here, "../.."),
  transpilePackages: [
    "@magpie/api-utils",
    "@magpie/auth",
    "@magpie/tailwind-config",
    "@magpie/ui",
  ],
  // Defensive security headers. The device-authorize page is the
  // canonical clickjacking target (an iframe could trick a logged-in
  // user into authorizing an attacker's CLI session), so we apply
  // anti-frame headers globally — none of our pages are meant to be
  // embedded.
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          // Modern browsers: definitive anti-iframe.
          { key: "Content-Security-Policy", value: "frame-ancestors 'none'" },
          // Legacy fallback (older browsers without CSP frame-ancestors).
          { key: "X-Frame-Options", value: "DENY" },
          // Block MIME-sniffing-based content-type confusion.
          { key: "X-Content-Type-Options", value: "nosniff" },
          // Don't leak full URLs to cross-origin links / referrers.
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
        ],
      },
    ];
  },
};

export default nextConfig;
