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
from integrations.models import Connection
from integrations.services import ConnectionNeeded, ConnectionService
from openmagpie_schema.connections import ConnectionKind
from openmagpie_schema.engine import EngineListResponse, EngineStatus

from . import registry


class EngineListView(AccountScopedAPIView):
    """GET /v1/engines: the account's LLM connection, with its reachability
    and models; none when it has none.
    `status()` never raises, so an unreachable server renders as
    `available=False, unreachable_reason=...`, and a connection that can't
    be used (its key unreadable, its address blocked) says why the same way:
    the endpoint always returns 200 (a "what is the state of the world"
    probe, not an action that can fail)."""

    def get(self, request):
        svc = ConnectionService(account_id=request.account_id)
        connection = svc.find_by_kind(ConnectionKind.OPENAI_COMPAT)
        if connection is None:
            return Response(EngineListResponse().model_dump(mode="json"))
        body = EngineListResponse(
            items=[_status(svc, connection)],
            default_kind=connection.kind,
            default_connection_id=str(connection.id),
        )
        return Response(body.model_dump(mode="json"))


def _status(svc: ConnectionService, connection: Connection) -> EngineStatus:
    """The connection's reachability: a call to its server, or why it can't
    be used, said the same way."""
    connection_id = str(connection.id)
    try:
        engine = registry.engine_of(svc.usable_of(connection).settings)
    except ConnectionNeeded as exc:
        return EngineStatus(
            kind=connection.kind, available=False, unreachable_reason=str(exc), connection_id=connection_id
        )
    return engine.status().model_copy(update={"connection_id": connection_id})
