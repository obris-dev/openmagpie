"""Centralized API route paths used by the CLI.

Only paths the CLI itself calls live here, not the full server surface.
Browser-only endpoints (signup, login, logout) are intentionally absent:
the CLI's path to credentials is device-flow, and its "logout" goes
through `tokens.revoke`.

Grouped into class-namespaces per domain so call sites read naturally:
`routes.auth.me`, `routes.auth.tokens.refresh`,
`routes.auth.device_session(sid)`.
"""

from __future__ import annotations

API_VERSION = "v1"
_AUTH = f"/{API_VERSION}/auth"
_FEEDS = f"/{API_VERSION}/feeds"
_WATCHES = f"/{API_VERSION}/watches"
_FEED_SOURCES = f"/{API_VERSION}/feed-sources"
_FEED_ITEMS = f"/{API_VERSION}/feed-items"
_ACTIONS = f"/{API_VERSION}/actions"
_ACTION_ACTIVITY = f"/{API_VERSION}/action-activity"
_ACTION_DELIVERIES = f"/{API_VERSION}/action-deliveries"
_BACKFILLS = f"/{API_VERSION}/action-backfills"
_ENGINES = f"/{API_VERSION}/engines"
_TELEMETRY = f"/{API_VERSION}/telemetry"
_WEBHOOKS = f"/{API_VERSION}/webhooks"
_CONNECTIONS = f"/{API_VERSION}/connections"
_OPENBOWER_SIGNALS = f"/{API_VERSION}/openbower/signals"


class auth:
    """`/v1/auth/*` routes the CLI consumes."""

    base = _AUTH
    me = f"{_AUTH}/me"
    device_sessions = f"{_AUTH}/device-sessions"

    @staticmethod
    def device_session(session_id: str) -> str:
        return f"{_AUTH}/device-sessions/{session_id}"

    class tokens:
        """`/v1/auth/tokens/*`, bearer token lifecycle (refresh + revoke)."""

        refresh = f"{_AUTH}/tokens/refresh"
        revoke = f"{_AUTH}/tokens/revoke"

    # Personal access tokens (long-lived CLI credentials).
    cli_tokens = f"{_AUTH}/cli-tokens"

    @staticmethod
    def cli_token(token_id: str) -> str:
        return f"{_AUTH}/cli-tokens/{token_id}"


class feeds:
    """`/v1/feeds/*` routes the CLI consumes."""

    collection = _FEEDS

    @staticmethod
    def detail(feed_id: str) -> str:
        return f"{_FEEDS}/{feed_id}"

    @staticmethod
    def sources(feed_id: str) -> str:
        return f"{_FEEDS}/{feed_id}/sources"

    @staticmethod
    def sources_seek(feed_id: str) -> str:
        # Move EVERY source watermark on the feed (the by-own-id form is
        # `feed_sources.seek` below).
        return f"{_FEEDS}/{feed_id}/sources/seek"

    @staticmethod
    def items(feed_id: str) -> str:
        # The feed-scoped item log (newest-first, cursor-paginated); the by-own-id
        # detail of one item is parent-qualified (see `feed_items` below).
        return f"{_FEEDS}/{feed_id}/items"

    @staticmethod
    def watches(feed_id: str) -> str:
        # The watches that read the feed: the watch list's shape, so
        # `watch list --feed` reads it (a scope flag, not a feed subcommand).
        return f"{_FEEDS}/{feed_id}/watches"


class feed_sources:
    """`/v1/feed-sources/<id>` — one source by its own ULID (a dependent record
    of its feed; the feed is resolved server-side, not passed in the path)."""

    @staticmethod
    def detail(source_id: str) -> str:
        return f"{_FEED_SOURCES}/{source_id}"

    @staticmethod
    def seek(source_id: str) -> str:
        return f"{_FEED_SOURCES}/{source_id}/seek"


class feed_items:
    """`/v1/feed-items/<id>`: one feed item by its own ULID (a dependent record
    of its feed; the LIST is `/v1/feeds/<id>/items`). Read-only."""

    @staticmethod
    def detail(item_id: str) -> str:
        return f"{_FEED_ITEMS}/{item_id}"


class watches:
    """`/v1/watches/*` routes the CLI consumes."""

    collection = _WATCHES

    @staticmethod
    def detail(watch_id: str) -> str:
        return f"{_WATCHES}/{watch_id}"

    @staticmethod
    def actions(watch_id: str) -> str:
        # Chain-level list/add stay watch-scoped (no action id yet). Per-action
        # ops (get/edit/delete/runs) live under `routes.actions`, keyed on the
        # action's own id.
        return f"{_WATCHES}/{watch_id}/actions"

    @staticmethod
    def connect_bower(watch_id: str) -> str:
        return f"{_WATCHES}/{watch_id}/connect-bower"

    @staticmethod
    def fields(watch_id: str) -> str:
        # The fields a step of a kind added to the watch could send (`?kind=`).
        return f"{_WATCHES}/{watch_id}/fields"


class actions:
    """`/v1/actions/*` — per-action ops keyed on the action's own ULID. The
    audit LISTS are nested here (`activity` = the run log, `deliveries`); the
    by-own-id detail of one run / delivery is parent-qualified (see `activity`
    / `deliveries` below)."""

    @staticmethod
    def detail(action_id: str) -> str:
        return f"{_ACTIONS}/{action_id}"

    @staticmethod
    def runs(action_id: str) -> str:
        # Method name follows the model (WatchActionRun); path follows the public
        # noun (activity). Phase 2 reshapes this client, so leave the name as-is.
        return f"{_ACTIONS}/{action_id}/activity"

    @staticmethod
    def deliveries(action_id: str) -> str:
        return f"{_ACTIONS}/{action_id}/deliveries"

    @staticmethod
    def fields(action_id: str) -> str:
        # The fields a step's map can name: the post's, other steps' outputs.
        return f"{_ACTIONS}/{action_id}/fields"

    @staticmethod
    def test(action_id: str) -> str:
        # Send a test from a saved delivery step, as saved.
        return f"{_ACTIONS}/{action_id}/test"

    @staticmethod
    def move(action_id: str) -> str:
        # Move the step to another place in its chain.
        return f"{_ACTIONS}/{action_id}/move"

    @staticmethod
    def backfill(action_id: str) -> str:
        # Submit a backfill of this action (the job's list + status are
        # parent-qualified at /v1/action-backfills; see the `action_backfills` class).
        return f"{_ACTIONS}/{action_id}/backfill"


class action_backfills:
    """`/v1/action-backfills` — this account's backfill jobs (list), and `<id>` for one
    job's status (the SUBMIT is `/v1/actions/<id>/backfill`). Parent-qualified with the
    `action-` prefix, like `action_activity` / `deliveries`."""

    collection = _BACKFILLS

    @staticmethod
    def detail(backfill_id: str) -> str:
        return f"{_BACKFILLS}/{backfill_id}"


class action_activity:
    """`/v1/action-activity/<id>` — one run ("activity entry") by its own ULID
    (a dependent record of its action; the LIST is `/v1/actions/<id>/activity`)."""

    @staticmethod
    def detail(activity_id: str) -> str:
        return f"{_ACTION_ACTIVITY}/{activity_id}"


class deliveries:
    """`/v1/action-deliveries/*` — one delivery's detail by its own ULID
    (a dependent record of its action, so the route is parent-qualified)."""

    @staticmethod
    def detail(delivery_id: str) -> str:
        return f"{_ACTION_DELIVERIES}/{delivery_id}"


class engines:
    """`/v1/engines/*` routes the CLI consumes."""

    collection = _ENGINES


class telemetry:
    """`/v1/telemetry`: read the anonymous-telemetry mode (any user); an account owner sets it."""

    base = _TELEMETRY


class webhooks:
    """`/v1/webhooks/*` routes the CLI consumes."""

    collection = _WEBHOOKS
    test = f"{_WEBHOOKS}/test"

    @staticmethod
    def detail(webhook_id: str) -> str:
        return f"{_WEBHOOKS}/{webhook_id}"

    @staticmethod
    def watches(webhook_id: str) -> str:
        # The watches with a step that sends to it: the watch list's shape, so
        # `watch list --webhook` reads it (as `feeds.watches`).
        return f"{_WEBHOOKS}/{webhook_id}/watches"


class connections:
    """`/v1/connections/*` routes the CLI consumes."""

    collection = _CONNECTIONS
    check = f"{_CONNECTIONS}/check"

    @staticmethod
    def detail(connection_id: str) -> str:
        return f"{_CONNECTIONS}/{connection_id}"

    @staticmethod
    def check_now(connection_id: str) -> str:
        # Check a saved connection now, keeping what it says (`check` is the
        # collection's: settings sent, nothing kept).
        return f"{_CONNECTIONS}/{connection_id}/check"

    @staticmethod
    def watches(connection_id: str) -> str:
        # The watches with a step that uses the connection: the watch list's
        # shape, so `watch list --connection` reads it (as `webhooks.watches`).
        return f"{_CONNECTIONS}/{connection_id}/watches"

    @staticmethod
    def slack_channels(connection_id: str) -> str:
        # The channels a Slack connection's bot can see, for a Slack step's channel recipient.
        return f"{_CONNECTIONS}/{connection_id}/slack-channels"

    @staticmethod
    def slack_users(connection_id: str) -> str:
        # The users in a Slack connection's workspace, for a Slack step's user recipient.
        return f"{_CONNECTIONS}/{connection_id}/slack-users"


class openbower_signals:
    """`/v1/openbower/signals/*` routes the CLI consumes."""

    collection = _OPENBOWER_SIGNALS
    # An existing signal saved by its webhook URL (the collection's POST
    # creates one in OpenBower).
    import_ = f"{_OPENBOWER_SIGNALS}/import"

    @staticmethod
    def detail(signal_id: str) -> str:
        return f"{_OPENBOWER_SIGNALS}/{signal_id}"

    @staticmethod
    def refresh(signal_id: str) -> str:
        return f"{_OPENBOWER_SIGNALS}/{signal_id}/refresh"

    @staticmethod
    def watches(signal_id: str) -> str:
        # The watches with a step that sends to it: the watch list's shape, so
        # `watch list --signal` reads it (as `webhooks.watches`).
        return f"{_OPENBOWER_SIGNALS}/{signal_id}/watches"
