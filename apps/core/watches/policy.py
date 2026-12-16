"""Server-side WatchAction-config POLICY (the Django/settings-coupled
guards that can't live in the pure shared `openmagpie-schema` package).

The watches analogue of `feeds.policy`. `enforce_action_policy` runs at
the write validation seam (serializer -> 400 ; service). Idempotent; pure
predicates over the already-shape-valid config.

Guards today:
  - a semantic_filter's or extract's `engine.kind`, when pinned, must be a
    registered engine (else the run 500s mid-poll instead of failing at create).
  - an action's kind is fixed once it exists (`kind_change_refusal` /
    `enforce_kind_unchanged`, a rule over the stored row, not the config): the
    views refuse a change up front (409 `kind_immutable`, like a feed's kind),
    and the service enforces it again as the backstop.
  - a save can't leave out a delivery's saved `fields` map or a kind's
    `KEPT_WHEN_SAVED` setting (a webhook's `auth`) (`outdated_client_refusal`):
    only a client older than that setting does, and it would drop what it
    can't see (400 `client_outdated`).
"""

from typing import Any

from django.conf import settings

from common.ssrf import destination_block_reason
from engine import registry as engine_registry
from openmagpie_schema.watch_actions import (
    BowerConfig,
    DeliveryCadenceFields,
    DeliveryConfigBase,
    EngineActionConfigBase,
    WatchActionConfigBase,
    WebhookConfig,
)


class PolicyError(ValueError):
    """A watch-action config violates server policy. Mapped to a 400 at
    the HTTP boundary; the message is operator-facing. `field`, when set, is
    the config path it's about (`auth.bearer.token`), so the refusal is
    reported under it (`policy_error_body`) rather than the config as a whole."""

    def __init__(self, message: str, field: str | None = None) -> None:
        super().__init__(message)
        self.field = field


def policy_error_body(exc: PolicyError) -> dict[str, Any]:
    """A step save's 400 body for `exc`: under its field when it names one
    (`{"config": {"auth.bearer.token": [...]}}`), else the config's own."""
    message = [str(exc)]
    return {"config": {exc.field: message} if exc.field else message}


def enforce_action_policy(config: WatchActionConfigBase) -> WatchActionConfigBase:
    """Apply every server policy guard on the action config; return it or
    raise `PolicyError`. Idempotent. Dispatches per kind ; kinds with no
    settings-coupled policy pass straight through."""
    if isinstance(config, EngineActionConfigBase):  # the LLM-backed kinds (filter, extract, + any future)
        _enforce_engine_registered(config)
    if isinstance(config, DeliveryConfigBase):
        enforce_digest_interval(config)
    if isinstance(config, (WebhookConfig, BowerConfig)):
        _enforce_url_safety(config.url)
    return config


def enforce_digest_interval(config: DeliveryCadenceFields) -> None:
    """A digest delivery's window length must be a sane bound (the flush
    cron's cadence). Only checked when delivery == DIGEST ; instant ignores
    the field."""
    if not config.is_digest():
        return
    lo, hi = settings.DIGEST_MIN_INTERVAL_SECONDS, settings.DIGEST_MAX_INTERVAL_SECONDS
    if not (lo <= config.digest_interval_seconds <= hi):
        raise PolicyError(
            f"digest_interval_seconds must be between {lo} and {hi} (got {config.digest_interval_seconds})"
        )


def _enforce_url_safety(url: str) -> None:
    """Write-time SSRF gate: reject a require-https violation or an
    IP-literal host in a blocked range. DNS resolution is deferred to send
    time (the impl re-checks with resolve_dns=True), since a hostname's
    address can change between create and delivery."""
    reason = destination_block_reason(
        url,
        require_https=settings.WEBHOOK_REQUIRE_HTTPS,
        block_private_ips=settings.WEBHOOK_BLOCK_PRIVATE_IPS,
        resolve_dns=False,
    )
    if reason:
        raise PolicyError(f"url rejected: {reason}")


def _enforce_engine_registered(config: EngineActionConfigBase) -> None:
    """A pinned `engine.kind` must be registered in this deployment (every
    engine-backed kind carries an `engine` via EngineActionConfigBase).

    Empty kind means "use the server default" (resolved at run time by the
    registry), so only a non-empty pin is checked here. Rejecting
    at the write boundary means the operator sees a clean 400 naming the
    bad kind + the available set, instead of every judge cycle 500ing on
    an unknown engine."""
    kind = config.engine.kind
    if not kind:
        # Defaulted at runtime ; the default itself is a deploy invariant
        # (settings + engine.registry), not operator input, so not gated here.
        return
    try:
        engine_registry.get(kind)
    except KeyError:
        raise PolicyError(
            f"unknown engine kind {kind!r}; registered: {engine_registry.kinds() or '(none)'} "
            f"(default is {engine_registry.DEFAULT_KIND!r}; leave engine.kind empty to use it)"
        ) from None


def kind_change_refusal(action_id: str, current_kind: str, requested_kind: str) -> str | None:
    """Why an edit can't move action `action_id` from `current_kind` to
    `requested_kind`, or None when the kind stays. An action's kind is fixed
    once it exists, so its run history (its counts, the runs list) is all of
    one kind; doing something else is a new action."""
    current, requested = str(current_kind), str(requested_kind)  # a kind enum reads as its value
    if current == requested:
        return None
    return (
        f"action {action_id!r} is a {current!r} action and its kind cannot be changed "
        f"(requested {requested!r}); add a new action and delete this one"
    )


def enforce_kind_unchanged(action_id: str, current_kind: str, requested_kind: str) -> None:
    """The service's backstop for `kind_change_refusal` (the views refuse first,
    with a 409, before anything is validated or written). Raises `PolicyError`."""
    refusal = kind_change_refusal(action_id, current_kind, requested_kind)
    if refusal is not None:
        raise PolicyError(refusal)


def outdated_client_refusal(
    label: str, config_cls: type[WatchActionConfigBase] | None, saved: dict[str, Any], sent: dict[str, Any]
) -> str | None:
    """Why a save of the step `label` (its config `saved`, of `config_cls`)
    can't take the config `sent`, or None: it leaves out a setting the step
    has saved that only a client older than that setting leaves out (its
    model ignores the key), so saving would drop what that client can't see.
    The settings are the kind's `KEPT_WHEN_SAVED`, each with what a current
    client sends to do without it (a delivery's `fields` map, a webhook's
    `auth`), said in the refusal."""
    if config_cls is None:
        return None
    for key, without in config_cls.KEPT_WHEN_SAVED.items():
        if key not in sent and saved.get(key):
            return (
                f"{label} leaves out its saved `{key}`. Send it back to keep it, or {without}. "
                f"If your magpie doesn't show `{key}`, upgrade it."
            )
    return None
