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
    """GET /v1/engines: the account's LLM connection, with its reachability
    and models; none when it has none.
    `status()` never raises, so an unreachable server renders as
    `available=False, unreachable_reason=...`, and a connection that can't
    be used (its key unreadable, its address blocked) says why the same way:
    the endpoint always returns 200 (a "what is the state of the world"
    probe, not an action that can fail)."""

    def get(self, request):
        probe = LLMProbeOperation(account_id=request.account_id)
        status, connection = probe.status(), probe.connection
        if status is None or connection is None:
            return Response(EngineListResponse().model_dump(mode="json"))
        body = EngineListResponse(
            items=[status], default_kind=engine_kind(connection), default_connection_id=str(connection.id)
        )
        return Response(body.model_dump(mode="json"))
