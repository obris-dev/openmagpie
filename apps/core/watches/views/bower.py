"""`POST /v1/watches/<id>/connect-bower`: send a watch's step to an OpenBower
custom signal, a new one or an existing one, saved in Settings | OpenBower
(services.bower_connect). `?dry_run=true` answers what it would do, saving
nothing."""

from __future__ import annotations

from pydantic import ValidationError as PydanticValidationError
from rest_framework import status
from rest_framework.response import Response

from common.api_params import wants_dry_run
from common.pydantic_errors import ROOT_KEY, pydantic_errors_to_drf
from integrations.api import connection_needed
from integrations.openbower.api import signal_refused_by_field
from integrations.openbower.exceptions import SignalError
from integrations.services import ConnectionNeeded
from openmagpie_schema.watch import (
    BOWER_CONNECT_ROUTES,
    BowerConnectResponse,
    BowerConnectStepNotSavedResponse,
    bower_connect_input_adapter,
)

from ..api import WatchScopedAPIView, chain_full, step_settings_unreadable
from ..serializers.steps import watch_action_wire
from ..services.bower_connect import (
    BowerConnectError,
    BowerConnectService,
    ResolvedSignal,
    StepNotSaved,
    StepSettingsUnreadable,
)
from ..services.watches._actions import ChainFullError


class WatchBowerConnectView(WatchScopedAPIView):
    def post(self, request, watch_id: str):
        try:
            body = bower_connect_input_adapter.validate_python(request.data)
        except PydanticValidationError as exc:
            return Response(_untagged(pydantic_errors_to_drf(exc)), status=status.HTTP_400_BAD_REQUEST)
        service = BowerConnectService(account_id=request.account_id)
        try:
            if wants_dry_run(request):
                plan = service.preview(self.watch, body, user_id=str(request.user.id))
                preview = _answer(plan.signal, plan.left_out_fields, dry_run=True)
                return Response(preview.model_dump(mode="json"), status=status.HTTP_200_OK)
            connection = service.connect(self.watch, body, user_id=str(request.user.id))
        except ConnectionNeeded as exc:
            return connection_needed(exc)
        except SignalError as exc:
            return signal_refused_by_field(exc)
        except ChainFullError as exc:
            return chain_full(str(exc))
        except StepSettingsUnreadable as exc:
            return step_settings_unreadable(str(exc))
        except StepNotSaved as exc:
            # The signal is saved: the client points the step at it, never making another.
            refusal = BowerConnectStepNotSavedResponse(
                detail=str(exc),
                signal_id=exc.signal_id,
                signal_name=exc.signal.label,
                column_map=exc.signal.column_map,
            )
            return Response(refusal.model_dump(mode="json"), status=status.HTTP_409_CONFLICT)
        except BowerConnectError as exc:
            # Under the body's fields when it's about them, as a form shows it; else the whole connect's.
            return Response(exc.errors or {"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        wire = watch_action_wire(connection.action)
        if wire is None:
            raise RuntimeError(f"the bower step {connection.action.id} saved just now does not render")
        answer = _answer(connection.signal, connection.left_out_fields, dry_run=False).model_copy(
            update={"action": wire}
        )
        return Response(answer.model_dump(mode="json"), status=status.HTTP_201_CREATED)


def _answer(signal: ResolvedSignal, left_out_fields: list[str], *, dry_run: bool) -> BowerConnectResponse:
    return BowerConnectResponse(
        dry_run=dry_run,
        external_id=signal.external_id,
        signal_id=signal.signal_id,
        signal_name=signal.label,
        columns=signal.columns,
        unmatched_fields=signal.unmatched_fields,
        left_out_fields=left_out_fields,
    )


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
