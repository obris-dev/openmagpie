"""Test helpers: a saved webhook written as stored (its target in the vault,
`shown` beside it), bypassing the service's checks, so a test can hold a row
today's checks refuse; and its stored target read back or replaced."""

from __future__ import annotations

import json
from typing import Any

import ulid

from vault.services import SecretService

from .models import Webhook
from .services import SECRET_OWNER_KIND, shown_of, typed_target


def stored_webhook(*, account_id: str, name: str, target: dict[str, Any], user_id: str = "u") -> Webhook:
    webhook = Webhook(id=str(ulid.ulid()), user_id=user_id, account_id=account_id, name=name)
    webhook.shown = shown_of(typed_target(target, webhook_id=str(webhook.id)))
    webhook.secret_id = SecretService(account_id=account_id).create(
        json.dumps(target), user_id=user_id, owner_kind=SECRET_OWNER_KIND, owner_id=str(webhook.id)
    )
    webhook.save(force_insert=True)
    return webhook


def stored_target(webhook: Webhook) -> dict[str, Any]:
    """The target as the vault holds it, secrets as typed."""
    vault = SecretService(account_id=webhook.account_id)
    return json.loads(vault.open(webhook.secret_id, owner_kind=SECRET_OWNER_KIND, owner_id=str(webhook.id)))


def store_target(webhook: Webhook, target: dict[str, Any]) -> None:
    """Replace the stored target as is (no checks), keeping `shown`."""
    SecretService(account_id=webhook.account_id).replace(
        webhook.secret_id, json.dumps(target), owner_kind=SECRET_OWNER_KIND, owner_id=str(webhook.id)
    )
