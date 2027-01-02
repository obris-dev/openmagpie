import logging
import os
import time
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

from accounts.constants import AccountsSignup
from common.env import env_bool, env_enum, env_host, env_list
from openmagpie_schema.instance import DeploymentMode
from plugins.db.config import load_db_config
from plugins.guards import resolve_entrypoint_allow, resolve_extra_apps, resolve_plugin_api_urls
from vault.box import EXAMPLE_FERNET_KEY, GENERATE_FERNET_KEY, env_fernet_key

# Log timestamps in UTC regardless of the host clock. Python's logging
# `asctime` uses `time.localtime` by default ; the app is TIME_ZONE="UTC",
# so force the formatter converter to match (and the datefmt carries a
# trailing `Z` to say so explicitly).
logging.Formatter.converter = time.gmtime

BASE_DIR = Path(__file__).resolve().parents[2]  # core/
REPO_ROOT = BASE_DIR.parents[1]  # repo root (apps/core -> apps -> root); the dev bind mount maps it to /app

SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]

# The key that seals account secrets at rest (vault.box.SecretBox):
# one Fernet key. Required, never derived from SECRET_KEY (rotating that is
# routine; this one can't change without re-encrypting what it sealed, which
# `make rotate-secrets-key` does: it stops core, re-encrypts every stored
# secret (the vault) with a new key, writes it here and starts core again).
SECRETS_ENCRYPTION_KEY = env_fernet_key("SECRETS_ENCRYPTION_KEY")

# Three environments: "cloud" (a deployed server behind its own domains ->
# conf.settings.cloud), "selfhost" (the self-hosted install, one address behind
# its proxy -> conf.settings.selfhost) and "local" (dev -> conf.settings.local).
# Unset defaults to "cloud" so a deploy that forgets DJANGO_ENV fails SAFE into
# locked-down settings; dev opts into "local" via .env (see
# apps/core/.env.example). The wsgi/asgi/manage entrypoints pick the settings
# module with the same "cloud" default. The locked-down defaults below follow
# `not IS_DEV`, so any environment that isn't explicitly dev gets them.
DJANGO_ENV = os.environ.get("DJANGO_ENV", "cloud")
IS_DEV = DJANGO_ENV == "local"
IS_CLOUD = DJANGO_ENV == "cloud"
IS_SELFHOST = DJANGO_ENV == "selfhost"

# `.env.example`'s key is public, so secrets sealed with it aren't secret:
# anything but dev refuses it (local dev may run on it; the quickstart and the
# self-host install write a fresh one).
if not IS_DEV and SECRETS_ENCRYPTION_KEY == EXAMPLE_FERNET_KEY:
    raise ImproperlyConfigured(
        f"SECRETS_ENCRYPTION_KEY holds .env.example's key, which everyone has. Generate your own: {GENERATE_FERNET_KEY}"
    )

# Who runs this instance, served to clients by `/v1/instance`. Separate from
# DJANGO_ENV: a self-hoster's server runs `selfhost` or `cloud` too, so only the
# openmagpie.ai deployment sets `hosted`. An unknown value stops boot rather
# than falling back to a mode the operator didn't pick.
OPENMAGPIE_DEPLOYMENT = env_enum("OPENMAGPIE_DEPLOYMENT", DeploymentMode, DeploymentMode.SELF_HOSTED)

# Who can create an account (accounts.constants.AccountsSignup): anyone by
# default; `first` takes only a server's first account (a single-owner
# install reachable by people who shouldn't have one).
ACCOUNTS_SIGNUP = env_enum("ACCOUNTS_SIGNUP", AccountsSignup, AccountsSignup.OPEN)

DJANGO_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Enables ArrayField (+ its lookups), used by waitlist.source_interests.
    "django.contrib.postgres",
]

THIRD_PARTY_APPS = [
    "corsheaders",
    "oauth2_provider",
    "rest_framework",
]

# Single source of truth for our apps: drives INSTALLED_APPS *and*
# `_APP_LOGGERS` below. Add an app here once and it gets a logger config
# automatically, no second list to keep in sync.
LOCAL_APPS = [
    "common",
    "accounts",
    "auth_api",
    "sources",
    "feeds",
    "engine",
    "watches",
    "vault",
    "integrations",
    "webhooks",
    "waitlist",
    "mailer",
    "links",
    "telemetry",
    "plugins",
]

# Forkable extensibility: a fork can add its own Django apps without editing this
# list, via a comma-separated OPENMAGPIE_EXTRA_APPS env var. They join LOCAL_APPS
# so each also gets a per-app logger (below). A name that collides with any
# already-installed app (Django, third-party, or local), or a duplicate within
# the env var itself, is a misconfig and fails loudly (resolve_extra_apps) rather
# than silently shadowing an app or registering one twice.
LOCAL_APPS += resolve_extra_apps(
    env_list("OPENMAGPIE_EXTRA_APPS"), installed=DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS
)

INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

AUTH_USER_MODEL = "accounts.User"

# ── Plugins ──────────────────────────────────────────────────────────────
# Self-registering plugin hooks loaded once at startup by the `plugins` app.
# PLUGIN_HOOKS holds `module:function` import paths (the no-packaging path,
# where a fork points OPENMAGPIE_PLUGIN_HOOKS at an in-repo hook).
#
# PLUGIN_ENTRYPOINT_ALLOW gates `openmagpie.plugins` entry-point discovery.
# Loading an entry point runs arbitrary code at boot, so the default follows the
# repo's fail-safe posture (see IS_DEV above): anything but dev defaults to an
# empty allowlist (no installed plugin loads until it is named), while `local`
# defaults to None (load every installed plugin), so only dev loads all by
# default. Setting OPENMAGPIE_PLUGIN_ALLOW overrides
# either default. Both env vars are comma-separated and OPENMAGPIE_-namespaced.
PLUGIN_HOOKS = env_list("OPENMAGPIE_PLUGIN_HOOKS")
PLUGIN_ENTRYPOINT_ALLOW: list[str] | None = resolve_entrypoint_allow(
    os.environ.get("OPENMAGPIE_PLUGIN_ALLOW"), default_when_unset=None if IS_DEV else []
)
# Dotted urlconf module paths a fork mounts UNDER the API version prefix (conf.urls);
# the module writes version-relative routes. Lets a fork add REST endpoints with zero
# core edits; unset -> none.
PLUGIN_API_URLS: list[str] = resolve_plugin_api_urls(os.environ.get("OPENMAGPIE_PLUGIN_API_URLS"))

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    # On the SHORTLINK_HOST, swap request.urlconf to links.urls so a bare `<code>`
    # resolves at the root. Runs before CommonMiddleware (which resolves the URL)
    # and no-ops on every other host, so it never touches the main API routes.
    "links.middleware.ShortLinkHostMiddleware",
    # CORS must come before CommonMiddleware so preflight responses get the
    # right headers regardless of other middleware short-circuiting.
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    # Tags request.surface (cli / web / api) for telemetry; reads a header only.
    "telemetry.middleware.SurfaceMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "conf.urls"

# The dedicated short-link host (a short domain). When a request arrives on this
# host, ShortLinkHostMiddleware swaps request.urlconf to links.urls so a bare
# `<code>` resolves to the redirect at the host root. Empty = the shortener is off.
SHORTLINK_HOST = os.environ.get("SHORTLINK_HOST", "").strip()

# Salt for the click-dedup IP hash. Defaults to SECRET_KEY but is a separate knob
# so rotating SECRET_KEY (a routine op) doesn't silently make historical ip_hash
# values incomparable, which would double-count uniques across the rotation.
SHORTLINK_IP_HASH_SALT = os.environ.get("SHORTLINK_IP_HASH_SALT") or SECRET_KEY

# Trust Cloudflare's CF-Connecting-IP / CF-IPCountry headers for click analytics.
# OFF by default: those headers are client-forgeable unless the origin is reachable
# ONLY through the CF tunnel (where the edge overwrites any supplied value). Turn on
# in the CF-fronted deployment (cloud.py); off-tunnel the click IP falls back to
# REMOTE_ADDR and country is left blank. Note: off-CF, correct per-visitor analytics
# require the origin to see the REAL client IP (direct exposure). Behind a plain
# reverse proxy REMOTE_ADDR is the proxy's IP for everyone, so dedup collapses to one
# bucket. There is no X-Forwarded-For knob here by design (that header is spoofable).
SHORTLINK_TRUST_CF_HEADERS = env_bool("SHORTLINK_TRUST_CF_HEADERS", "false")

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "conf.wsgi.application"

# Postgres, always. The app is a multi-writer pipeline (the long multi-source
# poll runs alongside the trigger / drain / flush crons); SQLite's
# single-writer whole-file lock serializes those into "database is locked"
# under real volume, whereas Postgres' MVCC + row-level locking lets the CAS
# `claim_due`, the `select_for_update` digest windows, and the poll lease work
# as designed. Params are env-driven (the docker stack points HOST at `db`).
# Persistent connections for the web workers (the short-lived cron commands
# reconnect each run anyway); shared by plugin databases so they don't diverge.
DB_CONN_MAX_AGE = int(os.environ.get("DB_CONN_MAX_AGE", "60"))
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("POSTGRES_DB", "openmagpie"),
        "USER": os.environ.get("POSTGRES_USER", "openmagpie"),
        # Required, no default: a missing password must fail loudly, not
        # silently fall back to a known credential (same rule as SECRET_KEY).
        "PASSWORD": os.environ["POSTGRES_PASSWORD"],
        "HOST": os.environ.get("POSTGRES_HOST", "localhost"),
        "PORT": os.environ.get("POSTGRES_PORT", "5432"),
        "CONN_MAX_AGE": DB_CONN_MAX_AGE,
    }
}

# Forkable extensibility: a fork can add its own database connections (and route
# its apps to them) via a JSON file pointed at by OPENMAGPIE_DB_CONFIG, so its
# tables live in whatever database it chooses and never enter core's schema or
# migrations. See plugins.db.config for the file shape. A conflicting alias, or a
# route to an unknown alias, fails loudly there.
PLUGIN_DB_ROUTING: dict[str, str] = {}
_db_config_path = os.environ.get("OPENMAGPIE_DB_CONFIG")
if _db_config_path:
    PLUGIN_DB_ROUTING = load_db_config(_db_config_path, DATABASES, conn_max_age=DB_CONN_MAX_AGE)

# One router, a no-op until an app is routed: it sends a routed app's models to
# its declared database and keeps every other app on `default`.
DATABASE_ROUTERS = ["plugins.db.routers.PluginAppRouter"]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

BASE_URL = os.environ["BASE_URL"]

# Where the PRODUCT APP lives (login, the browser-facing authorize URL the CLI
# prints during device flow, the cookie-auth Origin allowlist). Required;
# local.py / cloud.py supply env-specific defaults.
APP_BASE_URL = os.environ["APP_BASE_URL"]

# Where the MARKETING site lives (the public landing + waitlist). Used for
# links in outbound email; also an allowed CORS origin. Required (like
# APP_BASE_URL): an empty value would silently ship broken links in delivered
# mail, so fail at boot instead. local.py / cloud.py supply env-specific defaults.
MARKETING_BASE_URL = os.environ["MARKETING_BASE_URL"]

# All HTTP API routes are mounted under /{API_VERSION_PREFIX}/. The web
# frontend reads the same value from NEXT_PUBLIC_API_VERSION, keep them in
# lockstep when bumping versions.
API_VERSION_PREFIX = os.environ.get("API_VERSION_PREFIX", "v1")

# Product version: the release-please `.` track's version.txt at the repo root (NOT
# apps/core's own pyproject version, and NOT API_VERSION_PREFIX, the route/compat
# axis). It's always present (bind-mounted to /app in dev, COPY'd into the image), so
# we just read it; "unknown" only if it's somehow unreadable (best-effort: never crash
# settings import over a cosmetic string). Exposed on /healthz so a client can see what
# the server is running.
try:
    PRODUCT_VERSION = (REPO_ROOT / "version.txt").read_text(encoding="utf-8").strip() or "unknown"
except (OSError, UnicodeDecodeError):
    PRODUCT_VERSION = "unknown"

# Optional operator contact appended to the Reddit connector's User-Agent
# (`... (by /u/name)`), per Reddit's UA guidance. Empty -> the project URL is used.
REDDIT_USER_AGENT_CONTACT = os.environ.get("REDDIT_USER_AGENT_CONTACT", "").strip()

# Transactional email. Enqueued (mailer.OutboundEmail) by request handlers, then
# rendered out-of-process by the email-render service (EMAIL_RENDER_URL/render)
# and sent via Django's EMAIL_BACKEND by the send_outbound_emails drain. The
# backend defaults to the console backend so dev needs no SMTP creds (mail
# prints to the drain's output); prod points it at Brevo SMTP via env. See
# common.email.EmailService + apps/core/mailer.
#
# EMAIL_RENDER_URL has NO localhost default here (dev seeds it in local.py), so
# an unset value fails loudly (EmailRenderError) rather than POSTing to
# localhost. This does NOT silently skip: the drain retries the row to the
# attempts cap, then marks it FAILED (visible), so a missing/broken render URL
# surfaces instead of vanishing. Enqueue itself is a cheap insert, so a signup
# never blocks or fails on email.
EMAIL_RENDER_URL = os.environ.get("EMAIL_RENDER_URL", "").rstrip("/")
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", "OpenMagpie <noreply@openmagpie.ai>")
EMAIL_BACKEND = os.environ.get("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
EMAIL_HOST = os.environ.get("EMAIL_HOST", "")
EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", "true")
# Bounds BOTH the render request (httpx) and the SMTP send (Django reads
# EMAIL_TIMEOUT) so a hung render service or SMTP server can't pin a worker
# (the send_outbound_emails drain renders + sends out-of-request). Seconds.
EMAIL_TIMEOUT = int(os.environ.get("EMAIL_TIMEOUT", "10"))

# Outbound-email queue drain (mailer.send_outbound_emails). Mirror the
# WATCH_RUN_* tunables: a row is claimed (attempts++) only while attempts <
# MAX; past it it stays terminally FAILED. STALE_SECONDS reaps a SENDING row
# orphaned by a crashed worker back to PENDING; RETRY_SECONDS is the backoff a
# transient failure waits before the next attempt.
EMAIL_SEND_MAX_ATTEMPTS = int(os.environ.get("EMAIL_SEND_MAX_ATTEMPTS", "5"))
EMAIL_SEND_STALE_SECONDS = int(os.environ.get("EMAIL_SEND_STALE_SECONDS", "300"))
EMAIL_SEND_RETRY_SECONDS = int(os.environ.get("EMAIL_SEND_RETRY_SECONDS", "300"))

# CORS / CSRF for the web client. Empty by default so prod has to opt-in
# explicitly via env; `local.py` overrides with permissive dev defaults.
CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS")
CORS_ALLOW_CREDENTIALS = True
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS")

# The browser session cookies, `auth_token`, `auth_refresh` and the
# `auth_session` hint (set by auth_api.cookies). Secure-by-default in base; local.py loosens it for
# plain-HTTP dev, and selfhost.py sets "auto": Secure exactly when the request
# came over HTTPS (None here), for an install served over plain HTTP at its
# address and over HTTPS once it has a domain. Domain is unset (host-only)
# unless the web app and API are on different hosts, which
# common/session_scope.py checks at startup.
AUTH_COOKIE_SECURE: bool | None = (
    None
    if os.environ.get("AUTH_COOKIE_SECURE", "").strip().lower() == "auto"
    else env_bool("AUTH_COOKIE_SECURE", "true")
)
AUTH_COOKIE_DOMAIN = os.environ.get("AUTH_COOKIE_DOMAIN") or None

# OAuth Toolkit: minimal config, Bearer tokens via the password-equivalent
# path is handled by our own /v1/auth/login endpoint (which mints tokens via
# AccessToken/RefreshToken directly). Toolkit's HTTP endpoints are not
# mounted; refresh rotation is our own TokenService.Global.rotate, behind
# /v1/auth/session/refresh (browser) and /v1/auth/tokens/refresh (CLI).
REST_FRAMEWORK = {
    # Our custom auth (Bearer OR auth_token cookie) is the only auth scheme
    # in v0; permission gating is per-view via `IsAuthenticated`. No DRF
    # session auth, so CSRF is not enforced on our APIViews.
    # Order matters: the PAT class owns the `mgp_` bearer prefix and
    # returns None for everything else, so non-PAT bearers + cookies fall
    # through to BearerOrCookieAuthentication.
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "auth_api.authentication.PersonalAccessTokenAuthentication",
        "auth_api.authentication.BearerOrCookieAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [],
    "UNAUTHENTICATED_USER": None,
    # Clears the stale auth_token cookie on AuthenticationFailed so
    # browsers stop sending invalid credentials on every subsequent
    # request after a server-side revoke / expiry.
    "EXCEPTION_HANDLER": "auth_api.exception_handlers.auth_aware_exception_handler",
    # No DEFAULT_THROTTLE_CLASSES (the API isn't globally rate-limited).
    # An endpoint opts in via ScopedRateThrottle + `throttle_scope`; this maps
    # each scope to a rate: the public waitlist per IP, and every Send a test,
    # Settings' and each step's (a request out from the server, on demand),
    # per user (`watches.operations.send_test.TEST_THROTTLE_SCOPE`).
    "DEFAULT_THROTTLE_RATES": {
        "waitlist": os.environ.get("WAITLIST_THROTTLE_RATE", "30/hour"),
        "webhook_test": os.environ.get("WEBHOOK_TEST_THROTTLE_RATE", "10/minute"),
        # Every connection create, edit and check (one may call the service
        # with the key); reads aren't throttled.
        "connection_check": os.environ.get("CONNECTION_CHECK_THROTTLE_RATE", "10/minute"),
        # Every saved signal import, edit and refresh (each may ask
        # OpenBower for the signal's columns; a CLI import is two, its
        # preview and the save).
        "openbower_signal": os.environ.get("OPENBOWER_SIGNAL_THROTTLE_RATE", "10/minute"),
        # Every Slack channel list (a step's picker, opened again as it's
        # edited; each is up to five calls to Slack).
        "slack_channels": os.environ.get("SLACK_CHANNELS_THROTTLE_RATE", "30/minute"),
        # Every Slack user list (a step's person picker; each is up to ten
        # calls to Slack, which takes about twenty a minute from a workspace).
        "slack_users": os.environ.get("SLACK_USERS_THROTTLE_RATE", "10/minute"),
    },
}

OAUTH2_PROVIDER = {
    "ACCESS_TOKEN_EXPIRES_SECONDS": int(os.environ.get("ACCESS_TOKEN_EXPIRES_SECONDS", "3600")),
    "REFRESH_TOKEN_EXPIRE_SECONDS": int(os.environ.get("REFRESH_TOKEN_EXPIRE_SECONDS", str(14 * 86400))),
    "ROTATE_REFRESH_TOKEN": True,
    "SCOPES": {"read": "Read", "write": "Read and write"},
    "DEFAULT_SCOPES": ["read", "write"],
    "PKCE_REQUIRED": False,
}

# Device session (CLI login handshake) TTLs. Short, because the user is
# expected to authorize within minutes; the completed bag is even shorter
# since the CLI polls every 2s and needs only a brief window to pick it up.
DEVICE_SESSION_PENDING_TTL_SECONDS = int(os.environ.get("DEVICE_SESSION_PENDING_TTL_SECONDS", str(15 * 60)))
DEVICE_SESSION_COMPLETED_TTL_SECONDS = int(os.environ.get("DEVICE_SESSION_COMPLETED_TTL_SECONDS", str(5 * 60)))

# Cache (also used as the lock backend for scheduler concurrency control).
# Defaults to Django's db cache, zero-deps, survives process restart, fine
# for single-host. Swap to django-redis / memcached via env when there's a
# real reason (multi-host scheduler, ephemeral locks). Run
# `manage.py createcachetable` once after switching backends or on cold db.
CACHE_BACKEND = os.environ.get("CACHE_BACKEND", "django.core.cache.backends.db.DatabaseCache")
CACHE_LOCATION = os.environ.get("CACHE_LOCATION", "openmagpie_cache")
# The shortener's per-visitor click dedup is a high-volume PUBLIC writer, so it gets
# its OWN cache table. On the same DatabaseCache backend the default cache caps at
# MAX_ENTRIES=300 and culls unexpired rows: sharing it would let click writes evict
# live scheduler job locks (common.locks) / device sessions / throttle counters. A
# separate LOCATION isolates that (and lets the dedup table cull independently).
# `manage.py createcachetable` (no args) creates a table for EVERY DatabaseCache here.
CLICK_DEDUP_CACHE_LOCATION = os.environ.get("CLICK_DEDUP_CACHE_LOCATION", "openmagpie_clickdedup")
CACHES = {
    "default": {"BACKEND": CACHE_BACKEND, "LOCATION": CACHE_LOCATION},
    # Key must equal links.constants.CLICK_DEDUP_CACHE_ALIAS (settings can't import an
    # app module at load). A missing/renamed key does NOT raise: _seen_recently fails
    # open, silently disabling dedup, so a links test pins the alias into settings.CACHES.
    "clickdedup": {"BACKEND": CACHE_BACKEND, "LOCATION": CLICK_DEDUP_CACHE_LOCATION},
}

# Poll-lock LIVENESS window, NOT a cap on total poll time. The poll renews
# the lease after each source (common.locks.LockLease.renew), so a feed of
# any size polls under one continuously-held lock. This value only bounds how
# long a single source may take before a stalled/crashed worker is presumed
# dead and another may take over, so set it comfortably above the slowest
# single-source fetch (not above the whole cycle).
POLL_LOCK_TIMEOUT_SECONDS = int(os.environ.get("POLL_LOCK_TIMEOUT_SECONDS", "600"))

# Digest flush lock: one window's gather + emit + complete, so an overlapping
# flush pass (a lapsed job lease, a manual clear_job_locks) skips the window
# instead of emitting its batch twice. A flush is bounded by its cap-sized
# slices, each one webhook POST (WEBHOOK_TIMEOUT_SECONDS); 600s is well above
# a full DIGEST_MAX_BATCH_ITEMS window and still frees a crashed flush within
# minutes. A lapse costs one duplicate emit, the at-least-once mode receivers
# already dedup on the item key.
DIGEST_FLUSH_LOCK_TIMEOUT_SECONDS = int(os.environ.get("DIGEST_FLUSH_LOCK_TIMEOUT_SECONDS", "600"))

# Feed set-sources serialization lock. The critical section is the
# diff + bulk insert/delete + per-row meta updates ; bounded by the
# count of sources but not by network. 60s is well above a 1k-row
# reconcile and tight enough that a stuck CLI run unblocks.
FEED_SET_LOCK_TIMEOUT_SECONDS = int(os.environ.get("FEED_SET_LOCK_TIMEOUT_SECONDS", "60"))

# Watch-path chain-mutation lock. The critical section is a step add / remove
# (a snapshot, a dense-rank renumber and a bulk_update over a path's actions, at
# most PATH_MAX_ACTIONS), or a whole-watch edit (that plus its feed set and
# name), waiting at most on other short transactions' row locks (feeds, the
# watch, saved webhooks); no network. 30s is far above that and unblocks a stuck
# run; a whole-watch edit renews it before writing its chain and refuses (409)
# if it lapsed.
PATH_CHAIN_LOCK_TIMEOUT_SECONDS = int(os.environ.get("PATH_CHAIN_LOCK_TIMEOUT_SECONDS", "30"))
# A connection check's lock (`connection_check_lock`): one call to its service,
# 5s a step and 10s at worst (`guarded_request`'s overall deadline, twice the
# check's 5s), plus the address's DNS lookup, never renewed. 30s frees it
# if the checking worker dies; an overlap after a lapse is one redundant check.
CONNECTION_CHECK_LOCK_TIMEOUT_SECONDS = int(os.environ.get("CONNECTION_CHECK_LOCK_TIMEOUT_SECONDS", "30"))
# The background check of what connections' services report
# (`check_due_connections`, every minute): a connection is due again this
# many seconds (15 minutes) after each check (a new one at once), soonest due first. A
# pass takes at most a batch, this many at once, each bounded by its check's
# timeout: 50 at 4 is about 13 rounds, so up to ~2 minutes when every server
# times out, and single-flight skips the passes it overruns. About 750
# connections per refresh at best (fewer when servers time out); past that
# each waits longer, evenly. Raise the batch or the concurrency for more.
CONNECTION_REPORT_REFRESH_SECONDS = int(os.environ.get("CONNECTION_REPORT_REFRESH_SECONDS", "900"))
CONNECTION_REPORT_BATCH_CONNECTIONS = int(os.environ.get("CONNECTION_REPORT_BATCH_CONNECTIONS", "50"))
CONNECTION_REPORT_CONCURRENCY = int(os.environ.get("CONNECTION_REPORT_CONCURRENCY", "4"))

# Watch-action-run execution (process_due_runs drain).
# A run is ONE action vs ONE feed item (a semantic_filter = one ~120s LLM
# call), so these size against a single call, NOT a feed's source count.
# MAX_ATTEMPTS: the drain claims a run only while attempts < this (each
# claim burns one) ; past it the run stays terminally FAILED so a broken
# or worker-crashing run can't retry forever.
WATCH_RUN_MAX_ATTEMPTS = int(os.environ.get("WATCH_RUN_MAX_ATTEMPTS", "3"))
# RETRY_BACKOFF_SECONDS: how long a transient failure waits before its next
# attempt, times the attempts it has used (60s, then 120s, ...). It's the
# failed run's new scheduled_at, so the drain's "due" filter leaves it alone
# until then: a destination that's down isn't hit again straight away, and a
# run that failed this pass waits for a later one. At least 1s: at 0 a pass
# would retry a failure straight away until its attempts ran out.
WATCH_RUN_RETRY_BACKOFF_SECONDS = max(1, int(os.environ.get("WATCH_RUN_RETRY_BACKOFF_SECONDS", "60")))
# STALE_SECONDS: a run stuck in RUNNING longer than this is presumed crashed and
# reaped to FAILED. Sized above a run's worst-case wall-clock: the engine judge, up to
# (ENGINE_MAX_RETRIES + 1) x ~120s when the SDK retries a timing-out / 5xx backend (so
# ~360s at the default 2), plus (for an enrichment kind) a linked-article fetch up to
# ~30s direct + ~100s challenge-bypass sidecar. ~490s worst case still clears 600s, but
# raise this in step if you raise ENGINE_MAX_RETRIES. A slow-but-alive run is never
# false-reaped; a real crash recovers in <=10m.
WATCH_RUN_STALE_SECONDS = int(os.environ.get("WATCH_RUN_STALE_SECONDS", "600"))
# DRAIN_CONCURRENCY: how many runs process_due_runs drains at once (default 1 =
# serial). N>1 runs the network-bound judge in a thread pool while the CAS claim
# stays serial, so N is the number of concurrent engine calls. The `--concurrency`
# flag overrides this per invocation ; the env var lets the ticker (up-jobs, which
# passes no flag) scale without a Makefile edit. Keep N at or below the engine's rate
# limit (a 429 is retried with backoff up to ENGINE_MAX_RETRIES, then a retryable FAILED).
WATCH_RUN_DRAIN_CONCURRENCY = int(os.environ.get("WATCH_RUN_DRAIN_CONCURRENCY", "1"))

# Backfill jobs (process_due_backfills). A job is pure DB work (scan the source
# passes, optionally delete, bulk-enqueue), chunked, no LLM calls -- so it's not
# sized against the judge timeout. STALE_SECONDS is generous because a wide
# window can scan/enqueue many rows; a job reaped past it rejoins the pool (its
# setup is idempotent + delete-once guarded). Past MAX_ATTEMPTS a job stays FAILED.
WATCH_BACKFILL_MAX_ATTEMPTS = int(os.environ.get("WATCH_BACKFILL_MAX_ATTEMPTS", "3"))
WATCH_BACKFILL_STALE_SECONDS = int(os.environ.get("WATCH_BACKFILL_STALE_SECONDS", "900"))

# Refresh-token rotation lock failsafe. The critical section is one row
# read + revoke + mint, so milliseconds in practice; 30s leaves plenty
# of headroom if the DB is briefly slow.
REFRESH_TOKEN_LOCK_TIMEOUT_SECONDS = int(os.environ.get("REFRESH_TOKEN_LOCK_TIMEOUT_SECONDS", "30"))

# Digest delivery: bounds on a digest action's window length. The window
# open/close is coordinated by select_for_update on the window row (in the
# enqueueing / flushing transaction), not a cache lock, so it composes with
# the drain's completion transaction.
DIGEST_MIN_INTERVAL_SECONDS = int(os.environ.get("DIGEST_MIN_INTERVAL_SECONDS", "60"))
DIGEST_MAX_INTERVAL_SECONDS = int(os.environ.get("DIGEST_MAX_INTERVAL_SECONDS", str(7 * 86400)))
# Max items emitted in ONE digest flush. This is the MEMORY/payload bound: the
# flush loads every batched item's data to build one payload, so the cap is
# what keeps that bounded. A window with more pending runs drains over
# successive flushes, cap items each, oldest first ; the window stays open
# until fully drained. (Separately, the batch's id__in is chunked under the DB
# parameter ceiling — see common.db.ID_IN_CHUNK — so the cap can exceed it.)
DIGEST_MAX_BATCH_ITEMS = int(os.environ.get("DIGEST_MAX_BATCH_ITEMS", "500"))

# Deleting a deleted feed's items (`clean_deleted_feeds`, every minute): how
# many items one statement deletes (an id list, so at most
# common.db.ID_IN_CHUNK), and how long a pass keeps starting batches. The
# budget sits under the 60s cadence so a pass ends before the next tick; a
# bigger backlog just takes more passes.
FEED_CLEANUP_BATCH_ITEMS = int(os.environ.get("FEED_CLEANUP_BATCH_ITEMS", "5000"))
FEED_CLEANUP_PASS_BUDGET_SECONDS = float(os.environ.get("FEED_CLEANUP_PASS_BUDGET_SECONDS", "50"))

# Single-flight lock for scheduled jobs (SingleFlightCommand): a second
# run of the same command skips while one is in flight. Two knobs:
#
# LEASE: the liveness window, NOT a cap on pass length. SingleFlightCommand
# renews the lease from a background thread (every third of this value) for
# as long as the pass runs, so an hours-long pass stays locked while it is
# alive, and a pass that dies without releasing (a hard SIGKILL / OOM, or the
# core container being recreated under an exec'd pass, as `make upgrade`
# does) frees within one window instead of stranding every later pass. A
# normal exit, an exception, and a SIGTERM that reaches the run still release
# at once via the finally; `manage.py clear_job_locks` is the immediate manual
# release. Set it comfortably above the longest cache stall you would accept
# before a presumed-dead pass may be overlapped by the next one.
JOB_LOCK_LEASE_SECONDS = int(os.environ.get("JOB_LOCK_LEASE_SECONDS", "300"))
#
# MAX HOLD: the ceiling on one pass's total hold, the backstop for a pass that
# is alive but hung (renewing forever would otherwise strand the job exactly
# like an orphan used to). Past it the renewer stops renewing, logs, and the
# lease lapses, so the next pass may overlap the stuck one. Must sit well
# above the longest LEGITIMATE pass: measured on a real instance, poll passes
# run up to ~46 minutes and a drain pass with a deep backlog up to ~4 hours
# (each item judged synchronously, ~120s). A day keeps that margin.
JOB_LOCK_MAX_HOLD_SECONDS = int(os.environ.get("JOB_LOCK_MAX_HOLD_SECONDS", "86400"))
if JOB_LOCK_LEASE_SECONDS < 3 or JOB_LOCK_MAX_HOLD_SECONDS < JOB_LOCK_LEASE_SECONDS:
    # The renewer ticks every third of the lease, floored at 1s: a lease under 3s
    # ticks at or past its own window and flaps, and a ceiling below the lease
    # can never be reached before the lease itself lapses.
    raise ImproperlyConfigured(
        f"JOB_LOCK_LEASE_SECONDS must be >= 3 and JOB_LOCK_MAX_HOLD_SECONDS >= JOB_LOCK_LEASE_SECONDS "
        f"(got {JOB_LOCK_LEASE_SECONDS} and {JOB_LOCK_MAX_HOLD_SECONDS})."
    )
if "JOB_LOCK_TIMEOUT_SECONDS" in os.environ:
    # Named explicitly: an operator who set the old knob gets the fix, not a
    # silent fall-through to the defaults.
    raise ImproperlyConfigured(
        "JOB_LOCK_TIMEOUT_SECONDS is no longer read. The job lock is a renewed lease: set "
        "JOB_LOCK_LEASE_SECONDS (the liveness window, default 300) and/or "
        "JOB_LOCK_MAX_HOLD_SECONDS (the per-pass ceiling, default 86400) instead, and unset the old variable."
    )

# The LLM a new server's accounts start with. Each account keeps its own LLM
# connections (Settings | LLM connections, `/v1/connections`); these four are
# handed once to the accounts there: an upgrade's existing accounts (migration
# integrations 0003), or a new install's first account
# (`integrations.operations.seed.LLMConnectionSeedOperation`), and only then. Changing
# them later changes no account's connection. ENGINE_BASE_URL is the
# OpenAI-compatible `/v1` base URL (Ollama, vLLM, OpenAI, llama.cpp, LM
# Studio, ...), ENGINE_API_KEY its key (empty for a local server),
# ENGINE_MODEL the model steps use when they name none, and
# ENGINE_REASONING_EFFORT how hard a thinking model reasons (`none` turns it
# off; empty sends nothing). No address or no model hands nothing off.
ENGINE_BASE_URL = os.environ.get("ENGINE_BASE_URL", "")
ENGINE_API_KEY = os.environ.get("ENGINE_API_KEY", "")
ENGINE_MODEL = os.environ.get("ENGINE_MODEL", "")
ENGINE_REASONING_EFFORT = os.environ.get("ENGINE_REASONING_EFFORT", "").strip().lower()
# ENGINE_MAX_RETRIES: how many times the OpenAI client itself retries a transient
# failure (429 / 5xx / timeout) with exponential backoff + jitter, honoring
# Retry-After, BEFORE it surfaces to the drain. This is the smoothing layer that
# matters under WATCH_RUN_DRAIN_CONCURRENCY: without it a rate-limited judge
# fast-fails and the drain instantly claims the next run (which also fails), burning
# attempts across the whole queue. The drain's attempt-based retry is the outer net.
ENGINE_MAX_RETRIES = int(os.environ.get("ENGINE_MAX_RETRIES", "2"))

# Webhook-action security gates (consumed by the WebhookAction when it
# lands). Defaults assume single-tenant self-host with possible internal
# targets. Set stricter values via env for multi-tenant / public deployments.
WEBHOOK_REQUIRE_HTTPS = env_bool("WEBHOOK_REQUIRE_HTTPS", "false")
WEBHOOK_BLOCK_PRIVATE_IPS = env_bool("WEBHOOK_BLOCK_PRIVATE_IPS", "false")
# Per-POST timeout for a webhook delivery. One run is one POST; a hung
# receiver shouldn't tie up a drain slot, and the drain's stale-reaper is
# the backstop above this. 30s matches the v1 notifier.
WEBHOOK_TIMEOUT_SECONDS = int(os.environ.get("WEBHOOK_TIMEOUT_SECONDS", "30"))

# Source-fetch SSRF gate. Parallel to WEBHOOK_BLOCK_PRIVATE_IPS but for
# OUTBOUND-from-connector fetches (RSS, future HTTP-based connectors).
# When true, a Source create / set with an IP-literal URL pointing at a
# private / loopback / link-local / multicast / reserved address is
# rejected at the policy seam (PolicyError -> 400), and the connector
# additionally re-resolves on every outbound request (including
# redirects) so a public hostname that resolves to a private address,
# or a 302 to an internal target, is rejected at poll time as a
# ConnectorParseError. Default off matches the webhook policy posture:
# single-tenant self-host where the operator might legitimately watch
# an internal feed; flip on for multi-tenant / public deployments.
SOURCE_BLOCK_PRIVATE_IPS = env_bool("SOURCE_BLOCK_PRIVATE_IPS", "false")

# LLM-connection SSRF gate (`common.outbound_policy.LLM_POLICY`): refuse an
# account's LLM connection whose address is, or resolves to, a private
# address. Its own flag, apart from WEBHOOK_BLOCK_PRIVATE_IPS, so keeping
# webhooks off the network doesn't refuse a self-hosted server's local LLM
# (Ollama on this machine or the LAN). Never requires https. Default off for
# self-host; on for multi-tenant / public deployments.
LLM_BLOCK_PRIVATE_IPS = env_bool("LLM_BLOCK_PRIVATE_IPS", "false")

# The name this server reaches its own machine by, when it runs in a container
# (local.py and selfhost.py default it to `host.docker.internal`, which their
# compose files map): an LLM connection's address on localhost, 127.0.0.1,
# [::1] or 0.0.0.0 is reached there, and still shown as typed. Empty, an
# address is reached as typed (core run outside a container, or the hosted site).
LLM_LOCALHOST_ALIAS = env_host("LLM_LOCALHOST_ALIAS")

# Anti-bot challenge-bypass sidecar (shared connector primitive).
# Bot-management products flag Python TLS fingerprints and serve a JS-
# challenge page (HTTP 202, or 200-with-bot-HTML) in place of the real
# payload. When set, any connector mixing in `ChallengeBypassMixin`
# POSTs the failing URL to a FlareSolverr sidecar
# (https://github.com/FlareSolverr/FlareSolverr) which runs headless
# Chrome in its own container, passes the JS challenge, and returns
# the real body. Empty default (no localhost / docker fallback baked
# into prod settings) ; dev seeds the docker-compose service name in
# `conf.settings.local`.
# ALSO backs the linked-article enrichment fallback (watches.actions._external):
# when the direct pinned-IP fetch hits a challenge wall, the article is retried
# through this sidecar. SECURITY: the sidecar egresses via a real browser, so the
# pinned-IP SSRF guard cannot apply; that path pre-validates the (untrusted) URL's
# host and refuses private-resolving hosts, but still trusts the sidecar's egress
# (a self-hosted, operator-opted-in service). Leave empty to disable both uses.
SOURCE_CHALLENGE_BYPASS_URL = os.environ.get("SOURCE_CHALLENGE_BYPASS_URL", "")

# Allow the RSS connector to retry a failing fetch with TLS chain
# verification disabled. Some publisher feeds sit behind stale / self-
# signed / wrong-name certs and serve valid bodies once verification
# is dropped, BUT verify=False is a real MITM downgrade for feed
# content (anyone on-path can forge entries). Default off ; turn on
# only for single-tenant self-host where the operator accepts the
# trade-off.
SOURCE_ALLOW_INSECURE_TLS = env_bool("SOURCE_ALLOW_INSECURE_TLS", "false")

# Path to a Netscape-format cookies.txt for the YouTube connector's yt-dlp
# extraction. Public search needs no auth; cookies only widen coverage to
# entries whose extraction requires a signed-in session (age-gated videos,
# occasional bot challenges), which are otherwise skipped. Use a throwaway
# Google account. Empty (the default) disables it.
YOUTUBE_COOKIES_FILE = os.environ.get("YOUTUBE_COOKIES_FILE", "")

# Developer token for the Product Hunt connector (the GraphQL API v2). Create
# one at https://www.producthunt.com/v2/oauth/applications, and read Product
# Hunt's API terms of service to use the connector within them. Empty (the
# default) refuses producthunt_launches sources on feed writes and polls.
PRODUCT_HUNT_TOKEN = os.environ.get("PRODUCT_HUNT_TOKEN", "").strip()

# The sentence that ends a source refusal for a missing server setting
# (sources/required_settings.py); `{name}` is the setting. Each settings profile
# words it for how that deployment sets and loads its environment.
ENV_RELOAD_HINT: str = "{name} is not available in the server's environment."

# X (Twitter) connector session config. The connector authenticates with an
# existing x.com session, resolved per poll in priority order:
#   TWITTER_COOKIES_JSON      a full JSON dict of x.com cookies (inline env)
#   TWITTER_COOKIE_AUTH_TOKEN + TWITTER_COOKIE_CT0   the critical pair
#   TWITTER_COOKIES_FILE      path to one cookie export (JSON dict or a
#                             Get-cookies.txt-LOCALLY array)
#   TWITTER_CREDENTIALS_DIR   dir of *.json cookie exports, each with an
#                             optional <name>.proxy pin
# Empty values fall through to the next route; all empty = guest mode (the
# first search fails with a mapped `unauthorized`). See
# apps/core/credentials/README.md for the on-disk convention.
TWITTER_COOKIES_JSON = os.environ.get("TWITTER_COOKIES_JSON", "")
TWITTER_COOKIE_AUTH_TOKEN = os.environ.get("TWITTER_COOKIE_AUTH_TOKEN", "")
TWITTER_COOKIE_CT0 = os.environ.get("TWITTER_COOKIE_CT0", "")
TWITTER_COOKIES_FILE = os.environ.get("TWITTER_COOKIES_FILE", "")
TWITTER_CREDENTIALS_DIR = os.environ.get("TWITTER_CREDENTIALS_DIR", str(BASE_DIR / "credentials" / "twitter"))
# Egress proxy for X requests (twikit passes it to httpx); a per-credential
# <name>.proxy pin in TWITTER_CREDENTIALS_DIR overrides it.
TWITTER_PROXY = os.environ.get("TWITTER_PROXY", "")

# Product telemetry (anonymous, opt-out; see apps/core/telemetry + TELEMETRY.md).
# POSTHOG_API_KEY defaults to the baked-in PUBLIC, WRITE-ONLY PostHog project key
# (OpenMagpie's anonymous self-hosted project, PostHog Cloud US) so a self-hoster
# reaches our project with zero config -- the same kind of capture-only key every
# PostHog-instrumented web page exposes in page source (it cannot read data or
# administer the project). Override via env to route to your own PostHog, or set it
# empty to hard-disable ingestion. The real gate is the telemetry mode (off /
# anonymous), default UNSET, which emits by default until an operator opts out (off).
# Personal/admin keys never live in the repo.
POSTHOG_API_KEY = os.environ.get("POSTHOG_API_KEY", "phc_mVK4VyhTsbamByvtK42fPQH47irS9fbZMrarsaGP8bw6")
POSTHOG_HOST = os.environ.get("POSTHOG_HOST", "https://us.i.posthog.com")

# Telemetry is opt-OUT + the key is baked in, so a test DB's UNSET singleton would
# otherwise emit real events to the shared project (many tests fire telemetry without
# mocking the client). This runner stubs the PostHog SDK for the whole suite so
# `manage.py test` (local + CI) can never send. See conf/test_runner.py.
TEST_RUNNER = "conf.test_runner.NoTelemetryTestRunner"

# ── Logging ────────────────────────────────────────────────────────────
#
# App loggers are configured explicitly so the warnings the polling /
# delivery / engine code emits surface predictably regardless of
# Python's default lastResort handler quirks. App level is INFO by
# default; per-logger override via the `LOG_LEVEL_<APP>` env so an
# operator can crank `LOG_LEVEL_FEEDS=DEBUG` without editing code.
#
# Django's own loggers are left at framework defaults via
# `disable_existing_loggers=False`.

LOG_LEVEL_APP = os.environ.get("LOG_LEVEL_APP", "INFO").upper()


def _app_log_level(app: str) -> str:
    key = f"LOG_LEVEL_{app.upper()}"
    return os.environ.get(key, LOG_LEVEL_APP).upper()


# Derived from LOCAL_APPS so a new app can't ship without its logger
# config (the drift this avoids).
_APP_LOGGERS = tuple(LOCAL_APPS)

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "concise": {
            "format": "{asctime} {levelname:<7} {name}: {message}",
            "style": "{",
            "datefmt": "%Y-%m-%d %H:%M:%SZ",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "concise",
            # stdout so application logs interleave cleanly with
            # management-command output and `docker compose logs` (and
            # `tee` capture). Operational errors still get emitted via
            # logger.warning/.error (same handler, same stdout); we
            # don't split INFO/ERROR across streams in v0.
            "stream": "ext://sys.stdout",
        },
    },
    "loggers": {
        app: {
            "handlers": ["console"],
            "level": _app_log_level(app),
            "propagate": False,
        }
        for app in _APP_LOGGERS
    },
}
