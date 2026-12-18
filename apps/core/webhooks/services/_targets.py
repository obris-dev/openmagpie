"""A saved webhook's target as stored: its own fields (what the vault keeps),
typed back from storage without raising, and what a read shows of it."""

from __future__ import annotations

import logging
from typing import Any

from pydantic import ConfigDict, TypeAdapter, ValidationError

from openmagpie_schema.watch_actions import WebhookAuth, WebhookTarget
from openmagpie_schema.watch_enums import WebhookMethod

logger = logging.getLogger("webhooks")

# Hides what was sent in its errors: a token, password or key.
_AUTH = TypeAdapter(WebhookAuth, config=ConfigDict(hide_input_in_errors=True))


def target_fields(target: WebhookTarget) -> dict[str, Any]:
    """`target`'s own fields, secrets as typed: what the vault keeps."""
    return target.model_dump(mode="json", include=set(WebhookTarget.model_fields))


def typed_target(raw: dict[str, Any], *, webhook_id: str) -> WebhookTarget:
    """A stored target, typed, never raising: one today's checks refuse
    reads as stored, and each part that doesn't parse at all reads as its
    default (an auth that doesn't is none, and is entered again)."""
    try:
        return WebhookTarget.model_validate(raw)
    except ValidationError:
        logger.warning("webhook %s: its saved target doesn't pass today's checks", webhook_id)
    headers = raw.get("headers")
    return WebhookTarget.model_construct(
        url=str(raw.get("url") or ""),
        method=_or_default(lambda: WebhookMethod(raw.get("method")), WebhookMethod.POST),
        headers={str(name): str(value) for name, value in headers.items()} if isinstance(headers, dict) else {},
        auth=_or_default(lambda: _AUTH.validate_python(raw["auth"]), None) if raw.get("auth") else None,
    )


def shown_of(target: WebhookTarget) -> dict[str, Any]:
    """What every read shows of `target`: its method and the rest masked.
    Stored on the row (`Webhook.shown`): a change to what this masks needs
    a migration refreshing existing rows (core AGENTS.md, the vault rule)."""
    return {"method": target.method.value, **target.target_redacted()}


def _or_default(read: Any, default: Any) -> Any:
    """`read()`, or `default` when the stored value doesn't parse."""
    try:
        return read()
    except (ValueError, ValidationError):
        return default
