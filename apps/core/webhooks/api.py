"""Webhook-scope DRF pieces: the 404, the per-request service, and the view
base for `/v1/webhooks/<webhook_id>` (as `feeds/api.py`)."""

from __future__ import annotations

from functools import cached_property

from rest_framework import status
from rest_framework.exceptions import APIException

from accounts.api import AccountScopedAPIView, AccountScopedRequest
from common.fields import is_valid_ulid

from .models import Webhook
from .services import WebhookService


class WebhookNotFound(APIException):
    """404 for a webhook absent from the caller's account: the same body
    whether it never existed or belongs to another account."""

    status_code = status.HTTP_404_NOT_FOUND
    default_code = "not_found"

    def __init__(self, webhook_id: str) -> None:
        super().__init__(detail={"error": "not_found", "detail": f"no webhook {webhook_id}"}, code=self.default_code)


class WebhookSvcMixin:
    """Per-request `webhook_svc`, for any view that knows the account."""

    request: AccountScopedRequest

    @cached_property
    def webhook_svc(self) -> WebhookService:
        return WebhookService(account_id=self.request.account_id)

    def webhook_or_404(self, webhook_id: str) -> Webhook:
        """The account's webhook `webhook_id`; a 404 when it isn't one (an id
        that isn't a ULID, a NUL in it, never reaches the query)."""
        if not is_valid_ulid(webhook_id):
            raise WebhookNotFound(webhook_id)
        try:
            return self.webhook_svc.get(webhook_id)
        except Webhook.DoesNotExist:
            raise WebhookNotFound(webhook_id) from None


class WebhookScopedAPIView(WebhookSvcMixin, AccountScopedAPIView):
    """An endpoint about one webhook: `self.webhook` is the row, a 404 when
    it isn't the account's."""

    @cached_property
    def webhook(self) -> Webhook:
        return self.webhook_or_404(str(self.kwargs["webhook_id"]))
