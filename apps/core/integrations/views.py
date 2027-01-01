"""`/v1/connections`: an account's connections (list, create, read, edit,
delete), a check, Check now (`<id>/check`), each one's status as last
checked (`statuses`, per kind), and what uses an LLM or a Slack
connection (`<id>/used-by`, `<id>/watches`; its delete refused while a step
names it). A body is checked as the
shared models say (`ConnectionInput`, `ConnectionCheckInput`, then its
kind's settings); a refusal names its field. Every create, edit, check and
Check now is throttled per user (`connection_check`: one may call the
service); reads aren't."""

from __future__ import annotations

from pydantic import ValidationError as PydanticValidationError
from rest_framework import status
from rest_framework.response import Response

from accounts.api import AccountScopedAPIView
from common.api_params import parse_after, parse_limit, wants_dry_run
from common.pydantic_errors import pydantic_errors_to_drf
from openmagpie_schema.connection_kinds import keeps_report, kind_limit, step_resource_kind
from openmagpie_schema.connection_refusals import ConnectionDefaultDeleteRefusedResponse
from openmagpie_schema.connection_status import (
    ConnectionStatusItem,
    ConnectionStatusListResponse,
    ConnectionStatusResponse,
)
from openmagpie_schema.connections import (
    ConnectionCheckInput,
    ConnectionInput,
    ConnectionKind,
    ConnectionListResponse,
)
from openmagpie_schema.watch_actions import ActionResource
from watches.operations.resource_steps import (
    MAX_WATCHES_PAGE,
    NAMED_WATCHES,
    ResourceDeleteOperation,
    ResourceInUseError,
    ResourceUsedBy,
)

from .api import CallsOutThrottled, ConnectionNotFound, ConnectionScopedAPIView, ConnectionSvcMixin, connection_needed
from .models import Connection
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


def _conflict(exc: ConnectionChanged | ConnectionDefaultTaken) -> Response:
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


def _kind_refused(raw_kind: str) -> Response:
    choices = ", ".join(kind.value for kind in ConnectionKind)
    return Response({"kind": [f"no connection kind {raw_kind}; one of: {choices}"]}, status=status.HTTP_400_BAD_REQUEST)


class ConnectionListCreateView(_CallsOutThrottled, ConnectionSvcMixin, AccountScopedAPIView):
    """GET /v1/connections[?kind=] (newest first), POST /v1/connections."""

    def get(self, request):
        raw_kind = request.query_params.get("kind")
        try:
            kind = ConnectionKind(raw_kind) if raw_kind else None
        except ValueError:
            return _kind_refused(raw_kind or "")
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
    delete of a connection a step names (an LLM, a Slack workspace), of the
    default while others of its kind are left, and a PUT or DELETE another
    write came before, are 409s."""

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
            if (resource := _step_resource(self.connection)) is not None:
                # A step can use it: refused while one does, as a saved webhook's.
                ResourceDeleteOperation(request.account_id, resource).run()
            else:
                self.connection_svc.delete(self.connection)
        except ResourceInUseError as exc:
            return Response(exc.refusal().model_dump(mode="json"), status=status.HTTP_409_CONFLICT)
        except ConnectionGone:
            raise ConnectionNotFound(connection_id) from None
        except ConnectionChanged as exc:
            return _conflict(exc)
        except ConnectionDeleteRefused as exc:
            # Coded, so a client tells it from a delete that lost a race.
            refusal = ConnectionDefaultDeleteRefusedResponse(detail=str(exc))
            return Response(refusal.model_dump(mode="json"), status=status.HTTP_409_CONFLICT)
        return Response(status=status.HTTP_204_NO_CONTENT)


def _step_resource(connection: Connection) -> ActionResource | None:
    """The connection as a step names it, or None for a kind no step uses
    (its `CONNECTION_KINDS` entry's `step_resource`)."""
    resource_kind = step_resource_kind(ConnectionKind(connection.kind))
    return None if resource_kind is None else ActionResource(resource_kind, str(connection.id))


class _StepResourceMixin:
    """For a view about what uses one connection: its resource, a 404 for
    a kind no step uses (as for one that isn't the account's)."""

    connection: Connection

    def _resource(self) -> ActionResource:
        if (resource := _step_resource(self.connection)) is None:
            raise ConnectionNotFound(str(self.connection.id))
        return resource


class ConnectionUsedByView(_StepResourceMixin, ConnectionScopedAPIView):
    """GET /v1/connections/<id>/used-by: the watches with a step that names
    the connection (an LLM it runs on, a Slack workspace it posts through),
    newest first, each with how many of its steps do, a page at a time
    (`?after=<next_cursor>`, `?limit=`, at most `MAX_WATCHES_PAGE`): the Edit
    drawer's Used by and the in-use delete.
    An LLM default's counts the steps that name no connection, which run on
    it. 404 for a connection no step can use."""

    def get(self, request, connection_id: str):
        limit = parse_limit(request, default=NAMED_WATCHES, maximum=MAX_WATCHES_PAGE)
        used_by = ResourceUsedBy(request.account_id, self._resource(), row=self.connection)
        used = used_by.page(limit, after=parse_after(request))
        return Response(used.model_dump(mode="json"))


class ConnectionWatchesView(_StepResourceMixin, ConnectionScopedAPIView):
    """GET /v1/connections/<id>/watches: the watches with a step that names
    the connection (or runs on an LLM default, as Used by), newest first, a
    page at a time (`?after=`, `?limit=`), as the watch list answers them, for
    `magpie watch list --connection`. 404 for a connection no step can use."""

    def get(self, request, connection_id: str):
        page = ResourceUsedBy(request.account_id, self._resource(), row=self.connection).watches(
            after=parse_after(request), limit=parse_limit(request)
        )
        return Response(page.model_dump(mode="json"))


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


def _kinds_with_status() -> list[ConnectionKind]:
    """The kinds whose connections keep a status to list (a report, read up
    to the kind's limit)."""
    return [kind for kind in ConnectionKind if keeps_report(kind) and kind_limit(kind) is not None]


class ConnectionStatusListView(ConnectionSvcMixin, AccountScopedAPIView):
    """GET /v1/connections/statuses?kind=: each of the account's
    connections of a kind that keeps a report (`ConnectionStatusListResponse`,
    its order there), calling no service. 400 without a kind, or for one
    that keeps none."""

    def get(self, request):
        raw_kind = request.query_params.get("kind") or ""
        listed = _kinds_with_status()
        choices = ", ".join(kind.value for kind in listed)
        if not raw_kind:
            return Response({"kind": [f"pick a kind: {choices}"]}, status=status.HTTP_400_BAD_REQUEST)
        kind = next((kind for kind in listed if kind.value == raw_kind), None)
        if kind is None:
            return Response(
                {"kind": [f"no status is kept for {raw_kind} connections; pick one of: {choices}"]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        items = [
            ConnectionStatusItem.of_connection(
                read.report, checking=read.checking, connection_id=str(read.connection.id)
            )
            for read in self.connection_svc.reports.of_kind(kind)
        ]
        return Response(ConnectionStatusListResponse(items=items).model_dump(mode="json"))


class ConnectionCheckNowView(_CallsOutThrottled, ConnectionScopedAPIView):
    """POST /v1/connections/<id>/check (Check now): ask a saved
    connection's service now and keep what it says; while a check of it is
    already running, the report kept, marked `checking`. One that can't be
    used answers the coded 409, its report kept as unreachable. Throttled
    as the check is."""

    def post(self, request, connection_id: str):
        try:
            read = self.connection_svc.reports.check_now(self.connection)
        except ConnectionGone:
            raise ConnectionNotFound(connection_id) from None  # deleted since this request read it
        if read.needed is not None:
            return connection_needed(read.needed)
        body = ConnectionStatusResponse.of(read.report, checking=read.checking)
        return Response(body.model_dump(mode="json"))
