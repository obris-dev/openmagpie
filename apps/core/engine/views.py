"""HTTP entry points for /v1/engines.

`EngineListView` reports each of the account's LLM connections'
reachability, so a client can pre-flight the LLM before creating a filter
step, and list the models a step can pick from each. Account-scoped: the
connections are the account's own. Never returns secrets (an address isn't
one).
"""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from rest_framework.response import Response

from accounts.api import AccountScopedAPIView
from integrations.models import Connection
from integrations.services import ConnectionNeeded, ConnectionService
from openmagpie_schema.engine import EngineListResponse, EngineStatus

from . import registry

# The most connections one list probes (each a short call to its server, in
# parallel), and how many at once.
MAX_LISTED = 50
_PROBES_AT_ONCE = 8


class EngineListView(AccountScopedAPIView):
    """GET /v1/engines: the account's LLM connections, the default first,
    each with its reachability and models.

    `status()` never raises, so an unreachable server renders as
    `available=False, unreachable_reason=...`, and a connection that can't
    be used (its key unreadable, its address blocked) says why the same way:
    the endpoint always returns 200 (a "what is the state of the world"
    probe, not an action that can fail)."""

    def get(self, request):
        svc = ConnectionService(account_id=request.account_id)
        connections = svc.llms(MAX_LISTED)
        # The connections are read here; only the calls to their servers run
        # in the pool (no database work off this thread).
        probes = [_probe(svc, connection) for connection in connections]
        with ThreadPoolExecutor(max_workers=_PROBES_AT_ONCE) as pool:
            items = list(pool.map(lambda probe: probe(), probes))
        default = next((connection for connection in connections if connection.is_default), None)
        body = EngineListResponse(
            items=items,
            default_kind=default.kind if default else "",
            default_connection_id=str(default.id) if default else "",
        )
        return Response(body.model_dump(mode="json"))


def _probe(svc: ConnectionService, connection: Connection) -> Callable[[], EngineStatus]:
    """What finds one connection's reachability, named: a call to its
    server, or why it can't be used, said the same way."""
    connection_id, name = str(connection.id), connection.name
    try:
        engine = registry.engine_of(svc.usable_of(connection).settings)
    except ConnectionNeeded as exc:
        status = EngineStatus(
            kind=connection.kind, available=False, unreachable_reason=str(exc), connection_id=connection_id, name=name
        )
        return lambda: status
    return lambda: engine.status().model_copy(update={"connection_id": connection_id, "name": name})
