"""HTTP entry points for /v1/engines.

`EngineListView` reports the account's LLM connection's reachability, so a
client can pre-flight the LLM before creating a filter step, and list the
models a step can pick from. Account-scoped: the connection is the
account's own. Never returns secrets (an address isn't
one).
"""

from __future__ import annotations

from rest_framework.response import Response

from accounts.api import AccountScopedAPIView
from openmagpie_schema.engine import EngineListResponse

from .operations.probe import LLMProbeOperation, engine_kind


class EngineListView(AccountScopedAPIView):
    """GET /v1/engines: the account's default LLM connection, the one a step
    runs on, with its reachability and models; none when it has none.
    `default_status()` never raises, so an unreachable server renders as
    `available=False, unreachable_reason=...`, and a connection that can't
    be used (its key unreadable, its address blocked) says why the same way:
    the endpoint always returns 200 (a "what is the state of the world"
    probe, not an action that can fail)."""

    def get(self, request):
        probe = LLMProbeOperation(account_id=request.account_id)
        default = probe.default
        if default is None:
            return Response(EngineListResponse().model_dump(mode="json"))
        status = probe.default_status()
        body = EngineListResponse(
            items=[status] if status is not None else [],
            default_kind=engine_kind(default),
            default_connection_id=str(default.id),
        )
        return Response(body.model_dump(mode="json"))
