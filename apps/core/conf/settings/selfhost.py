"""Self-hosted install settings. `DJANGO_ENV=selfhost` -> `conf.settings.selfhost`.

The server a self-hosted install runs: the published core image (gunicorn)
behind the install's proxy, which serves the web app and this API from ONE
address (`/v1/*` here, everything else to the web). Production-safe like
`cloud.py`, without its openmagpie.ai defaults: the install answers at
whatever IP, hostname or domain its owner reaches it by, so nothing names a
host.

    DJANGO_ENV=selfhost        selects this settings module
    DJANGO_SECRET_KEY     (S)  long random string (the installer writes one)
    SECRETS_ENCRYPTION_KEY (S) Fernet key sealing account secrets at rest (the
                               installer writes one; keep it with your backups)
    POSTGRES_HOST / POSTGRES_PASSWORD   the install's database
    ENGINE_BASE_URL / ENGINE_MODEL / ENGINE_API_KEY   the LLM

What this sets, each overridable in the install's .env:
- Any Host is served (ALLOWED_HOSTS, unset): the install has no fixed name.
  List the names to accept only those (a domain install, say); the install's
  own names (core, localhost, 127.0.0.1, which its health check and web app
  use) are always accepted.
- Links into the app (the CLI's sign-in link) are built from the request, and
  the cookie check accepts the request's own origin (APP_BASE_URL / BASE_URL
  stay unset; common/web_urls.py, auth_api/authentication.py).
- Session cookies are Secure exactly when the request came over HTTPS
  (AUTH_COOKIE_SECURE=auto): plain HTTP at an IP on your network, HTTPS once
  the install has a domain. The proxy says which (X-Forwarded-Proto), and
  terminates TLS itself, so nothing here redirects.
- Sign-up is open (ACCOUNTS_SIGNUP=open). On a fresh server the web app sends
  its first visitor to sign-up.
- An LLM connection's address on localhost is reached on this machine
  (LLM_LOCALHOST_ALIAS=host.docker.internal, which compose.yaml maps). Empty,
  localhost is core's own container.

Who can reach the install is the operator's call; these close it down:
- ACCOUNTS_SIGNUP=first: only the server's first account, then sign-up closes
  (an install reachable by people who shouldn't have an account).
- ALLOWED_HOSTS=<names>: serve only those names (with its own, above).
- WEBHOOK_BLOCK_PRIVATE_IPS / SOURCE_BLOCK_PRIVATE_IPS=true, and
  WEBHOOK_REQUIRE_HTTPS=true: keep webhooks and sources off private and
  plain-HTTP addresses (off by default, so they can reach your own network).
- LLM_BLOCK_PRIVATE_IPS=true: keep accounts' LLM connections off private
  addresses (off by default, so a local LLM works whatever the above say).
- Left at base.py's defaults: no short-link domain and no outbound email
  (both are the hosted site's).
"""

import os

# Seeded BEFORE base.py reads them. Empty means "the request's own origin"
# (see above); MARKETING_BASE_URL only feeds the hosted waitlist's email.
os.environ.setdefault("BASE_URL", "")
os.environ.setdefault("APP_BASE_URL", "")
os.environ.setdefault("MARKETING_BASE_URL", "https://openmagpie.ai")
os.environ.setdefault("AUTH_COOKIE_SECURE", "auto")
os.environ.setdefault("LLM_LOCALHOST_ALIAS", "host.docker.internal")

from common.env import env_list

from .base import *  # noqa: F403

DEBUG = False

# Any Host unless the operator names them: the install is reached by IP,
# hostname or domain, none of which it knows in advance. Named, the install's
# own names stay: its health check calls 127.0.0.1 and the web app's server
# calls `core`.
_INTERNAL_HOSTS = ["core", "localhost", "127.0.0.1"]
ALLOWED_HOSTS = [*named, *_INTERNAL_HOSTS] if (named := env_list("ALLOWED_HOSTS")) else ["*"]

# Behind the install's proxy: the address and scheme the browser used come
# from its forwarded headers (Caddy sets both).
USE_X_FORWARDED_HOST = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# The proxy owns HTTPS (and HTTP -> HTTPS once a domain is set), so core
# never redirects: an install at a plain IP must keep working over HTTP.
SECURE_SSL_REDIRECT = False
