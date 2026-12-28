"""`/v1/connections`: an account's connections (list, create, read, edit,
delete) and a check. A body is checked as the shared models say
(`ConnectionInput`, `ConnectionCheckInput`, then its kind's settings); a
refusal names its field. Every create, edit and check is throttled per user
(`connection_check`: one may call the service); reads aren't."""

from __future__ import annotations

from pydantic import ValidationError as PydanticValidationError
from rest_framework import status
from rest_framework.response import Response

from accounts.api import AccountScopedAPIView
from common.api_params import parse_after, parse_limit, wants_dry_run
from common.pydantic_errors import pydantic_errors_to_drf
from openmagpie_schema.connections import (
    ConnectionCheckInput,
    ConnectionInput,
    ConnectionKind,
    ConnectionListResponse,
)

from .api import CallsOutThrottled, ConnectionNotFound, ConnectionScopedAPIView, ConnectionSvcMixin
from .serializers import connection_mutation, connection_wire
from .services import (
    ConnectionChanged,
    ConnectionDefaultTaken,
    ConnectionDeleteRefused,
    ConnectionGone,
    ConnectionRefused,
)


def _refused(exc: ConnectionRefused) -> Response:
    return Response({exc.field: [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)


def _conflict(exc: ConnectionChanged | ConnectionDefaultTaken | ConnectionDeleteRefused) -> Response:
    """A write refused as things are now (another came between this one's
    read and its write, or the default can't go yet): a 409 saying so."""
    return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)


def _invalid(exc: PydanticValidationError) -> Response:
    """A kind's settings that don't parse: each error under its setting's
    own name (`api_key`), as a refusal and a check name it."""
    return Response(pydantic_errors_to_drf(exc), status=status.HTTP_400_BAD_REQUEST)


class _CallsOutThrottled(CallsOutThrottled):
    """Writes call the service: the `connection_check` throttle."""

    throttle_scope = "connection_check"
    calls_out = ("POST", "PUT")


class ConnectionListCreateView(_CallsOutThrottled, ConnectionSvcMixin, AccountScopedAPIView):
    """GET /v1/connections[?kind=] (newest first), POST /v1/connections."""

    def get(self, request):
        raw_kind = request.query_params.get("kind")
        try:
            kind = ConnectionKind(raw_kind) if raw_kind else None
        except ValueError:
            choices = ", ".join(kind.value for kind in ConnectionKind)
            return Response(
                {"kind": [f"no connection kind {raw_kind}; one of: {choices}"]}, status=status.HTTP_400_BAD_REQUEST
            )
        limit = parse_limit(request)
        # One row past the page proves there is a next one.
        rows = self.connection_svc.list(after=parse_after(request), limit=limit + 1, kind=kind)
        page = rows[:limit]
        next_cursor = str(page[-1].id) if len(rows) > limit and page else None
        body = ConnectionListResponse(items=[connection_wire(row) for row in page], next_cursor=next_cursor)
        return Response(body.model_dump(mode="json"))

    def post(self, request):
        try:
            data = ConnectionInput.model_validate(request.data)
        except PydanticValidationError as exc:
            return _invalid(exc)
        dry_run = wants_dry_run(request)
        try:
            if dry_run:
                connection = self.connection_svc.build(user_id=str(request.user.id), data=data)
            else:
                connection = self.connection_svc.create(user_id=str(request.user.id), data=data)
        except ConnectionDefaultTaken as exc:
            return _conflict(exc)
        except ConnectionRefused as exc:
            return _refused(exc)
        except PydanticValidationError as exc:
            return _invalid(exc)
        body = connection_mutation(connection, dry_run=dry_run).model_dump(mode="json")
        return Response(body, status=status.HTTP_200_OK if dry_run else status.HTTP_201_CREATED)


class ConnectionDetailView(_CallsOutThrottled, ConnectionScopedAPIView):
    """GET / PUT / DELETE /v1/connections/<id>; a delete disconnects. A
    delete of the default while others of its kind are left, and a PUT or
    DELETE another write came before, are 409s."""

    def get(self, request, connection_id: str):
        return Response(connection_wire(self.connection).model_dump(mode="json"))

    def put(self, request, connection_id: str):
        try:
            data = ConnectionInput.model_validate(request.data)
        except PydanticValidationError as exc:
            return _invalid(exc)
        dry_run = wants_dry_run(request)
        try:
            connection = self.connection_svc.update(self.connection, data, dry_run=dry_run)
        except ConnectionGone:
            raise ConnectionNotFound(connection_id) from None
        except (ConnectionChanged, ConnectionDefaultTaken) as exc:
            return _conflict(exc)
        except ConnectionRefused as exc:
            return _refused(exc)
        except PydanticValidationError as exc:
            return _invalid(exc)
        return Response(connection_mutation(connection, dry_run=dry_run).model_dump(mode="json"))

    def delete(self, request, connection_id: str):
        try:
            self.connection_svc.delete(self.connection)
        except ConnectionGone:
            raise ConnectionNotFound(connection_id) from None
        except (ConnectionChanged, ConnectionDeleteRefused) as exc:
            return _conflict(exc)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ConnectionCheckView(_CallsOutThrottled, ConnectionSvcMixin, AccountScopedAPIView):
    """POST /v1/connections/check: what the service says of these settings,
    saving nothing. With `connection_id`, a secret sent back masked is that
    connection's (checking a change before it's saved). 200 with the
    answer, whether it worked or not."""

    def post(self, request):
        try:
            data = ConnectionCheckInput.model_validate(request.data)
        except PydanticValidationError as exc:
            return _invalid(exc)
        prior = self.connection_or_404(data.connection_id) if data.connection_id else None
        try:
            result = self.connection_svc.check(data, prior)
        except ConnectionRefused as exc:
            return _refused(exc)
        except PydanticValidationError as exc:
            return _invalid(exc)
        return Response(result.model_dump(mode="json"))
