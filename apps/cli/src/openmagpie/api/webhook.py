"""Saved webhooks API resource client: `/v1/webhooks`. The request and
response models live once in the shared `openmagpie_schema.webhooks`."""

from __future__ import annotations

from typing import Any

from openmagpie_schema.webhooks import (
    WebhookInput,
    WebhookListResponse,
    WebhookMutationResponse,
    WebhookTestResponse,
    WebhookWire,
)

from .. import routes
from ..http import MagpieClient

__all__ = ["WebhookApi", "WebhookInput", "WebhookMutationResponse", "WebhookWire"]


class WebhookApi:
    """Resource client for `/v1/webhooks`."""

    def __init__(self, http: MagpieClient) -> None:
        self._http = http

    def list(self, *, after: str | None = None, limit: int | None = None) -> WebhookListResponse:
        """One page, newest first; pass the previous page's `next_cursor` as
        `after` (opaque). `next_cursor` is None when no more rows exist."""
        params: dict[str, Any] = {}
        if after:
            params["after"] = after
        if limit is not None:
            params["limit"] = limit
        raw = self._http.get(routes.webhooks.collection, params=params or None)
        return WebhookListResponse.model_validate(raw)

    def get(self, webhook_id: str) -> WebhookWire:
        return WebhookWire.model_validate(self._http.get(routes.webhooks.detail(webhook_id)))

    def create(self, body: dict[str, Any], *, dry_run: bool = False) -> WebhookMutationResponse:
        params = {"dry_run": "true"} if dry_run else None
        raw = self._http.post(routes.webhooks.collection, json_body=body, params=params)
        return WebhookMutationResponse.model_validate(raw)

    def update(self, webhook_id: str, body: dict[str, Any], *, dry_run: bool = False) -> WebhookMutationResponse:
        params = {"dry_run": "true"} if dry_run else None
        raw = self._http.put(routes.webhooks.detail(webhook_id), json_body=body, params=params)
        return WebhookMutationResponse.model_validate(raw)

    def delete(self, webhook_id: str) -> None:
        self._http.delete(routes.webhooks.detail(webhook_id))

    def test(self, body: dict[str, Any]) -> WebhookTestResponse:
        """Send a sample delivery to a target (`webhook_id` set: a masked
        secret is that saved webhook's)."""
        return WebhookTestResponse.model_validate(self._http.post(routes.webhooks.test, json_body=body))
