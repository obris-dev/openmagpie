"""`POST /v1/watches/<id>/connect-bower`: connect the watch to an OpenBower
custom signal, a new one or an existing one, by adding the `bower` action
(services.bower_connect). `?dry_run=true` answers what it would do, adding
nothing."""

from __future__ import annotations

from pydantic import ValidationError as PydanticValidationError
from rest_framework import status
from rest_framework.response import Response

from common.api_params import wants_dry_run
from common.pydantic_errors import ROOT_KEY, pydantic_errors_to_drf
from openmagpie_schema.connections import ConnectionKind, ConnectionNeededResponse
from openmagpie_schema.watch import BOWER_CONNECT_ROUTES, BowerConnectResponse, bower_connect_input_adapter

from ..api import WatchScopedAPIView
from ..serializers.steps import watch_action_wire
from ..services.bower_connect import (
    ActionNotAdded,
    BowerAnsweredOddly,
    BowerConnectError,
    BowerConnectService,
    BowerUnreachable,
    NotConnected,
)

# The status each refusal answers with: the request's fault (400) unless it's
# one of these (none of which comes from another, so the order doesn't matter).
_STATUS: dict[type[BowerConnectError], int] = {
    NotConnected: status.HTTP_409_CONFLICT,
    ActionNotAdded: status.HTTP_409_CONFLICT,
    BowerUnreachable: status.HTTP_502_BAD_GATEWAY,
    BowerAnsweredOddly: status.HTTP_502_BAD_GATEWAY,
}


class WatchBowerConnectView(WatchScopedAPIView):
    def post(self, request, watch_id: str):
        try:
            body = bower_connect_input_adapter.validate_python(request.data)
        except PydanticValidationError as exc:
            return Response(_untagged(pydantic_errors_to_drf(exc)), status=status.HTTP_400_BAD_REQUEST)
        service = BowerConnectService(account_id=request.account_id)
        try:
            if wants_dry_run(request):
                plan = service.preview(self.watch, body)
                preview = BowerConnectResponse(
                    dry_run=True,
                    signal_id=plan.signal_id,
                    signal_label=plan.signal_label,
                    columns=plan.columns,
                    unmatched_fields=plan.unmatched_fields,
                    left_out_fields=plan.left_out_fields,
                )
                return Response(preview.model_dump(mode="json"), status=status.HTTP_200_OK)
            connection = service.connect(self.watch, body)
        except NotConnected as exc:
            return Response(_connection_needed(exc).model_dump(mode="json"), status=_status_of(exc))
        except BowerConnectError as exc:
            return Response({"detail": str(exc)}, status=_status_of(exc))
        wire = watch_action_wire(connection.action)
        if wire is None:
            raise RuntimeError(f"the bower action {connection.action.id} added just now does not render")
        answer = BowerConnectResponse(
            dry_run=False,
            signal_id=connection.signal_id,
            signal_label=connection.signal_label,
            columns=connection.columns,
            unmatched_fields=connection.unmatched_fields,
            left_out_fields=connection.left_out_fields,
            action=wire,
        )
        return Response(answer.model_dump(mode="json"), status=status.HTTP_201_CREATED)


def _untagged(errors: dict[str, list[str]]) -> dict[str, list[str]]:
    """The 400 under the body's own paths: the route a body took (`new`,
    `existing`) is pydantic's first path segment, not a field it sent. A
    refusal of the whole body (an older client still sending a key) goes
    under the root, as a body that takes neither route."""
    out: dict[str, list[str]] = {}
    for path, messages in errors.items():
        route, _, rest = path.partition(".")
        key = (rest or ROOT_KEY) if route in BOWER_CONNECT_ROUTES else path
        out.setdefault(key, []).extend(messages)
    return out


def _status_of(exc: BowerConnectError) -> int:
    for cls, code in _STATUS.items():
        if isinstance(exc, cls):
            return code
    return status.HTTP_400_BAD_REQUEST


def _connection_needed(exc: NotConnected) -> ConnectionNeededResponse:
    """The 409 a client reads to say how to fix it (the CLI's command, the
    web's connection page)."""
    return ConnectionNeededResponse(
        error=exc.problem,
        kind=ConnectionKind.OPENBOWER,
        connection_id=exc.connection_id,
        fields=list(exc.fields),
        detail=str(exc),
    )
