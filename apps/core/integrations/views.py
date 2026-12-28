"""`/v1/connections`: an account's connections (list, create, read, edit,
delete), a check, and what uses an LLM connection (its Used by; its delete
refused while a step runs on it, and the default's while others are left). A body is checked as the shared models say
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
    LLM_KINDS,
    ConnectionCheckInput,
    ConnectionInput,
    ConnectionInUseResponse,
    ConnectionKind,
    ConnectionListResponse,
)
from openmagpie_schema.watch_actions import ActionResource
from openmagpie_schema.watch_enums import ActionResourceKind
from watches.operations.resource_steps import (
    MAX_WATCHES_PAGE,
    NAMED_WATCHES,
    ResourceDeleteOperation,
    ResourceInUseError,
    ResourceUsedBy,
)

from .api import CallsOutThrottled, ConnectionNotFound, ConnectionScopedAPIView, ConnectionSvcMixin
from .serializers import connection_mutation, connection_wire
from .services import ConnectionChanged, ConnectionGone, ConnectionRefused


def _refused(exc: ConnectionRefused) -> Response:
    return Response({exc.field: [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)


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
        except ConnectionRefused as exc:
            return _refused(exc)
        except PydanticValidationError as exc:
            return _invalid(exc)
        body = connection_mutation(connection, dry_run=dry_run).model_dump(mode="json")
        return Response(body, status=status.HTTP_200_OK if dry_run else status.HTTP_201_CREATED)


class ConnectionDetailView(_CallsOutThrottled, ConnectionScopedAPIView):
    """GET / PUT / DELETE /v1/connections/<id>; a delete disconnects. An LLM
    connection's is refused (409) while a step runs on it, and (400) while
    it's the default and others are left."""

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
        except ConnectionChanged as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        except ConnectionRefused as exc:
            return _refused(exc)
        except PydanticValidationError as exc:
            return _invalid(exc)
        return Response(connection_mutation(connection, dry_run=dry_run).model_dump(mode="json"))

    def delete(self, request, connection_id: str):
        try:
            if ConnectionKind(self.connection.kind) in LLM_KINDS:
                ResourceDeleteOperation(request.account_id, _llm_resource(self.connection.id)).run()
            else:
                self.connection_svc.delete(self.connection)
        except ResourceInUseError as exc:
            refusal = ConnectionInUseResponse(detail=str(exc), **exc.used.model_dump())
            return Response(refusal.model_dump(mode="json"), status=status.HTTP_409_CONFLICT)
        except ConnectionRefused as exc:
            return _refused(exc)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ConnectionUsedByView(ConnectionScopedAPIView):
    """GET /v1/connections/<id>/used-by: the watches with a step that runs
    on the LLM connection, newest first, each with how many of its steps do,
    a page at a time (`?after=<next_cursor>`, `?limit=`, at most
    `MAX_WATCHES_PAGE`): the Edit drawer's Used by and the in-use delete. A
    step on the default without naming it isn't counted (it moves with the
    default)."""

    def get(self, request, connection_id: str):
        limit = parse_limit(request, default=NAMED_WATCHES, maximum=MAX_WATCHES_PAGE)
        used = ResourceUsedBy(request.account_id, _llm_resource(self.connection.id)).page(
            limit, after=parse_after(request)
        )
        return Response(used.model_dump(mode="json"))


def _llm_resource(connection_id: object) -> ActionResource:
    """The LLM connection as a step points at it, for what uses it."""
    return ActionResource(ActionResourceKind.LLM_CONNECTION, str(connection_id))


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
