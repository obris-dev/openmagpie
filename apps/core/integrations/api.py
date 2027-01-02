"""Connection-scope DRF pieces: the 404, the per-request service, the view
base for `/v1/connections/<connection_id>` (as `webhooks/api.py`), and the
coded 409 any view answers for a request that needs a connection it can't
use (`connection_needed`)."""

from __future__ import annotations

from collections.abc import Sequence
from functools import cached_property

from rest_framework import status
from rest_framework.exceptions import APIException
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import BaseThrottle, ScopedRateThrottle
from rest_framework.views import APIView

from accounts.api import AccountScopedAPIView, AccountScopedRequest
from common.fields import is_valid_ulid
from openmagpie_schema.connection_refusals import ConnectionNeededResponse

from .models import Connection
from .services import ConnectionNeeded, ConnectionService


def connection_needed(exc: ConnectionNeeded) -> Response:
    """409 `ConnectionNeededResponse`: what's wrong (`detail`), the kind,
    which connection and the settings to enter again; each client says how
    to fix it."""
    body = ConnectionNeededResponse(
        error=exc.problem,
        kind=exc.kind,
        connection_id=exc.connection_id,
        fields=list(exc.fields),
        detail=str(exc),
    )
    return Response(body.model_dump(mode="json"), status=status.HTTP_409_CONFLICT)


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


class CallsOutThrottled(APIView):
    """A view whose methods call an outside service (a connection's check,
    OpenBower's columns, a Slack connection's channel or user list): the `calls_out`
    methods add the `throttle_scope` throttle, per user, to whatever the
    view has; the others don't. Each view module sets both."""

    calls_out: Sequence[str] = ()
    request: Request

    def get_throttles(self) -> list[BaseThrottle]:
        throttles = list(super().get_throttles())
        if self.request.method in self.calls_out:
            throttles.append(ScopedRateThrottle())
        return throttles
