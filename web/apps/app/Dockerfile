# Production image for the app (the web UI), as a self-hosted install runs
# it: the server `next build` emits, behind the install's proxy. Build
# context is the web/ workspace (the single pnpm lock and every member
# manifest live there); the dev shell compose mounts the source into is
# web/Dockerfile, and openmagpie.ai's app deploys to Workers instead.
#
# NEXT_PUBLIC_* values are inlined into the browser bundle by `next build`,
# so they are build arguments. NEXT_PUBLIC_API_URL has NO default: the app
# refuses to serve in production without one, and a default here would
# hide a misconfigured build. The published image is built with "/" (the
# API on the page's own origin), so it names no host and runs at any
# address. API_INTERNAL_URL, where this server reaches the API, is read at
# runtime and the install sets it (http://core:8000), since inside the
# container localhost is the container itself.

# ---------- deps ----------
FROM node:24-alpine AS deps
WORKDIR /web
ENV PNPM_HOME=/pnpm
# corepack takes the pnpm version from the workspace manifest's
# packageManager. Every package the lock names is downloaded from the lock
# alone, so no member manifest is copied here and a new workspace package
# needs no line in this file. The store is a build cache mount: on a builder
# that keeps it, a lock change downloads only what's new. A builder that
# restores this layer from a remote cache (CI) gets the mount empty, which is
# why the install below prefers the store rather than requiring it.
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
RUN --mount=type=cache,id=pnpm-store,target=/pnpm/store \
    corepack enable && corepack prepare --activate \
    && pnpm config set store-dir /pnpm/store \
    && pnpm fetch

# ---------- build ----------
FROM deps AS build
ARG NEXT_PUBLIC_API_URL
# Browser analytics, your own PostHog's; none unless the build says so (the
# published image carries none). Baked in at build, like every NEXT_PUBLIC_
# value: a runtime env can't turn it on.
ARG NEXT_PUBLIC_POSTHOG_KEY=""
ARG NEXT_PUBLIC_POSTHOG_HOST=""
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL \
    NEXT_PUBLIC_POSTHOG_KEY=$NEXT_PUBLIC_POSTHOG_KEY \
    NEXT_PUBLIC_POSTHOG_HOST=$NEXT_PUBLIC_POSTHOG_HOST \
    NEXT_TELEMETRY_DISABLED=1
COPY . .
# Links the app and its workspace packages from the store fetched above
# (marketing, blog and email-render are left out by the filter), downloading
# only what an empty cache mount lacks.
RUN --mount=type=cache,id=pnpm-store,target=/pnpm/store \
    test -n "$NEXT_PUBLIC_API_URL" || { echo "NEXT_PUBLIC_API_URL is required (\"/\" for the API on the page's own origin)" >&2; exit 1; }; \
    pnpm install --prefer-offline --frozen-lockfile --filter @magpie/app... \
    && pnpm --filter @magpie/app exec next build

# ---------- runtime ----------
FROM node:24-alpine
WORKDIR /web
ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    HOSTNAME=0.0.0.0 \
    PORT=3000
# The standalone output keeps the workspace layout, so the server lives at
# apps/app/server.js and expects its static and public files beside it. The
# tree stays root-owned and read-only to the runtime user; the server writes
# only its cache, so that directory alone is handed over.
COPY --from=build /web/apps/app/.next/standalone ./
COPY --from=build /web/apps/app/.next/static ./apps/app/.next/static
COPY --from=build /web/apps/app/public ./apps/app/public
RUN mkdir -p apps/app/.next/cache && chown 1000:1000 apps/app/.next/cache
# Numeric, the same uid the core image runs as.
USER 1000
EXPOSE 3000
CMD ["node", "apps/app/server.js"]
