"""Connection-scope DRF pieces: the 404, the per-request service, and the
view base for `/v1/connections/<connection_id>` (as `webhooks/api.py`)."""

from __future__ import annotations

from functools import cached_property

from rest_framework import status
from rest_framework.exceptions import APIException

from accounts.api import AccountScopedAPIView, AccountScopedRequest
from common.fields import is_valid_ulid

from .models import Connection
from .services import ConnectionService


class ConnectionNotFound(APIException):
    """404 for a connection absent from the caller's account: the same body
    whether it never existed or belongs to another account."""

    status_code = status.HTTP_404_NOT_FOUND
    default_code = "not_found"

    def __init__(self, connection_id: str) -> None:
        detail = {"error": "not_found", "detail": f"no connection {connection_id}"}
        super().__init__(detail=detail, code=self.default_code)


class ConnectionSvcMixin:
    """Per-request `connection_svc`, for any view that knows the account."""

    request: AccountScopedRequest

    @cached_property
    def connection_svc(self) -> ConnectionService:
        return ConnectionService(account_id=self.request.account_id)

    def connection_or_404(self, connection_id: str) -> Connection:
        """The account's connection `connection_id`; a 404 when it isn't one
        (an id that isn't a ULID never reaches the query)."""
        if not is_valid_ulid(connection_id):
            raise ConnectionNotFound(connection_id)
        try:
            return self.connection_svc.get(connection_id)
        except Connection.DoesNotExist:
            raise ConnectionNotFound(connection_id) from None


class ConnectionScopedAPIView(ConnectionSvcMixin, AccountScopedAPIView):
    """An endpoint about one connection: `self.connection` is the row, a 404
    when it isn't the account's."""

    @cached_property
    def connection(self) -> Connection:
        return self.connection_or_404(str(self.kwargs["connection_id"]))
