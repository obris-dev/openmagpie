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
from integrations.api import connection_needed
from integrations.openbower.api import signal_refused
from integrations.openbower.exceptions import SignalError
from integrations.services import ConnectionNeeded
from openmagpie_schema.watch import BOWER_CONNECT_ROUTES, BowerConnectResponse, bower_connect_input_adapter

from ..api import WatchScopedAPIView
from ..serializers.steps import watch_action_wire
from ..services.bower_connect import ActionNotAdded, BowerConnectError, BowerConnectService, CreatedNotAdded

# The status each of the connect's own refusals answers with: the request's
# fault (400) unless it's one of these (none of which comes from another, so
# the order doesn't matter). OpenBower's refusals are `signal_refused`'s.
_STATUS: dict[type[BowerConnectError], int] = {
    ActionNotAdded: status.HTTP_409_CONFLICT,
    CreatedNotAdded: status.HTTP_502_BAD_GATEWAY,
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
                    external_id=plan.external_id,
                    signal_label=plan.signal_label,
                    columns=plan.columns,
                    unmatched_fields=plan.unmatched_fields,
                    left_out_fields=plan.left_out_fields,
                )
                return Response(preview.model_dump(mode="json"), status=status.HTTP_200_OK)
            connection = service.connect(self.watch, body)
        except ConnectionNeeded as exc:
            return connection_needed(exc)
        except SignalError as exc:
            return signal_refused(exc)
        except BowerConnectError as exc:
            return Response({"detail": str(exc)}, status=_status_of(exc))
        wire = watch_action_wire(connection.action)
        if wire is None:
            raise RuntimeError(f"the bower action {connection.action.id} added just now does not render")
        answer = BowerConnectResponse(
            dry_run=False,
            external_id=connection.external_id,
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
