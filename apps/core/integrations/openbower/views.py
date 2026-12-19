"""`/v1/openbower/signals`: an account's saved OpenBower signals (list,
create in OpenBower, import an existing one, read, edit, refresh columns,
delete). A body is checked as the shared models say
(`OpenBowerSignalCreate`, `OpenBowerSignalImport`, `OpenBowerSignalEdit`);
a refusal names its field, a connection a create can't use is the coded
409, and OpenBower not answering is a 502. Every create, import, edit and
refresh asks OpenBower, so they're throttled per user (`openbower_signal`);
reads and deletes aren't."""

from __future__ import annotations

from pydantic import ValidationError as PydanticValidationError
from rest_framework import status
from rest_framework.response import Response

from accounts.api import AccountScopedAPIView
from common.api_params import parse_after, parse_limit, wants_dry_run
from common.pydantic_errors import pydantic_errors_to_drf
from openmagpie_schema.openbower import (
    OpenBowerSignalCreate,
    OpenBowerSignalEdit,
    OpenBowerSignalImport,
    OpenBowerSignalListResponse,
)

from ..api import CallsOutThrottled, connection_needed
from ..services import ConnectionNeeded
from .api import SignalNotFound, SignalScopedAPIView, SignalSvcMixin, signal_refused_by_field
from .exceptions import SignalError
from .serializers import signal_mutation, signal_wire
from .services.signals import SignalChanged, SignalGone


def _invalid(exc: PydanticValidationError) -> Response:
    return Response(pydantic_errors_to_drf(exc), status=status.HTTP_400_BAD_REQUEST)


class _CallsOutThrottled(CallsOutThrottled):
    """Creates, imports, edits and refreshes ask OpenBower: the
    `openbower_signal` throttle (an edit that only renames counts too)."""

    throttle_scope = "openbower_signal"
    calls_out = ("POST", "PATCH")


class SignalListCreateView(_CallsOutThrottled, SignalSvcMixin, AccountScopedAPIView):
    """GET /v1/openbower/signals (newest first), POST (create one in
    OpenBower with the account's connection; `?dry_run` checks the name and
    the connection and makes nothing)."""

    def get(self, request):
        limit = parse_limit(request)
        after = parse_after(request)
        # One row past the page proves there is a next one.
        rows = self.signal_svc.list(after=after, limit=limit + 1)
        page = rows[:limit]
        next_cursor = str(page[-1].id) if len(rows) > limit and page else None
        body = OpenBowerSignalListResponse(items=[signal_wire(row) for row in page], next_cursor=next_cursor)
        return Response(body.model_dump(mode="json"))

    def post(self, request):
        try:
            data = OpenBowerSignalCreate.model_validate(request.data)
        except PydanticValidationError as exc:
            return _invalid(exc)
        dry_run = wants_dry_run(request)
        try:
            signal = self.signal_svc.create(user_id=str(request.user.id), data=data, dry_run=dry_run)
        except ConnectionNeeded as exc:
            return connection_needed(exc)
        except SignalError as exc:
            return signal_refused_by_field(exc)
        body = signal_mutation(signal, dry_run=dry_run).model_dump(mode="json")
        return Response(body, status=status.HTTP_200_OK if dry_run else status.HTTP_201_CREATED)


class SignalImportView(_CallsOutThrottled, SignalSvcMixin, AccountScopedAPIView):
    """POST /v1/openbower/signals/import: an existing signal saved by its
    webhook URL, no connection needed (`?dry_run` reads its columns and
    saves nothing)."""

    def post(self, request):
        try:
            data = OpenBowerSignalImport.model_validate(request.data)
        except PydanticValidationError as exc:
            return _invalid(exc)
        dry_run = wants_dry_run(request)
        try:
            signal = self.signal_svc.import_signal(user_id=str(request.user.id), data=data, dry_run=dry_run)
        except SignalError as exc:
            return signal_refused_by_field(exc)
        body = signal_mutation(signal, dry_run=dry_run).model_dump(mode="json")
        return Response(body, status=status.HTTP_200_OK if dry_run else status.HTTP_201_CREATED)


class SignalDetailView(_CallsOutThrottled, SignalScopedAPIView):
    """GET / PATCH / DELETE /v1/openbower/signals/<id>: a PATCH changes only
    what it sends (a name, a rotated webhook URL); a delete leaves the signal
    in OpenBower."""

    def get(self, request, signal_id: str):
        return Response(signal_wire(self.signal).model_dump(mode="json"))

    def patch(self, request, signal_id: str):
        try:
            data = OpenBowerSignalEdit.model_validate(request.data)
        except PydanticValidationError as exc:
            return _invalid(exc)
        dry_run = wants_dry_run(request)
        try:
            signal = self.signal_svc.update(self.signal, data, dry_run=dry_run)
        except SignalGone:
            raise SignalNotFound(signal_id) from None
        except SignalChanged as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        except SignalError as exc:
            return signal_refused_by_field(exc)
        return Response(signal_mutation(signal, dry_run=dry_run).model_dump(mode="json"))

    def delete(self, request, signal_id: str):
        self.signal_svc.delete(self.signal)
        return Response(status=status.HTTP_204_NO_CONTENT)


class SignalRefreshView(_CallsOutThrottled, SignalScopedAPIView):
    """POST /v1/openbower/signals/<id>/refresh: its columns read again from
    OpenBower."""

    def post(self, request, signal_id: str):
        try:
            signal = self.signal_svc.refresh(self.signal)
        except SignalGone:
            raise SignalNotFound(signal_id) from None
        except SignalChanged as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        except SignalError as exc:
            return signal_refused_by_field(exc)
        return Response(signal_mutation(signal, dry_run=False).model_dump(mode="json"))
