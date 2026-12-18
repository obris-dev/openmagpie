"""Saved webhooks on the wire: every read shows `shown`, the target masked
when it was saved (`WebhookTarget.target_redacted`), so no response carries
a live token and no read opens the vault."""

from __future__ import annotations

from typing import Any

from openmagpie_schema.webhooks import WebhookMutationResponse, WebhookWire

from .models import Webhook


def _wire_fields(webhook: Webhook) -> dict[str, Any]:
    return {
        "id": str(webhook.id) if webhook.id else None,
        "name": webhook.name,
        **webhook.shown,
        "user_id": webhook.user_id,
        "created_at": webhook.created_at,
    }


def webhook_wire(webhook: Webhook) -> WebhookWire:
    return WebhookWire.model_validate(_wire_fields(webhook))


def webhook_mutation(webhook: Webhook, *, dry_run: bool) -> WebhookMutationResponse:
    return WebhookMutationResponse.model_validate({**_wire_fields(webhook), "dry_run": dry_run})
