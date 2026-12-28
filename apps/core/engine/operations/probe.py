"""How an account's LLM connections are doing: a call to each one's server,
or why it can't be used, said the same way (`EngineStatus`). The one probe
`/v1/engines` (every connection) and `manage.py engine_status` (the
default) use."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from engine.engines import Engine
from integrations.models import Connection
from integrations.services import ConnectionNeeded, ConnectionService
from openmagpie_schema.connections import API_FIELD, ConnectionKind, OpenAICompatSettings
from openmagpie_schema.engine import EngineStatus

from .. import registry

# The most of an account's LLM connections one probe calls (each a short
# models read, made at once).
MAX_PROBED = 20


class LLMProbeOperation:
    """The account's LLM connections, probed, the default first. Never
    raises: an unreachable server or a connection that can't be used (its
    key unreadable, its address blocked) is `available=False` with the reason."""

    def __init__(self, *, account_id: str) -> None:
        self.svc = ConnectionService(account_id=account_id)

    @property
    def default(self) -> Connection | None:
        return self.svc.default_of(ConnectionKind.LLM)

    def statuses(self) -> list[EngineStatus]:
        """Each connection's status (at most `MAX_PROBED`), the default first.
        The secrets are opened here (the database's work); the servers are
        called at once."""
        connections = self.svc.several(ConnectionKind.LLM, MAX_PROBED)
        engines = [self._engine(connection) for connection in connections]
        with ThreadPoolExecutor(max_workers=max(1, len(connections))) as pool:
            return list(pool.map(_status, connections, engines))

    def default_status(self) -> EngineStatus | None:
        """The default connection's status, or None when the account has none."""
        default = self.default
        return None if default is None else _status(default, self._engine(default))

    def _engine(self, connection: Connection) -> Engine | ConnectionNeeded:
        try:
            return registry.engine_of(self.svc.usable_of(connection).settings)
        except ConnectionNeeded as exc:
            return exc


def _status(connection: Connection, engine: Engine | ConnectionNeeded) -> EngineStatus:
    connection_id, name = str(connection.id), connection.name
    if isinstance(engine, ConnectionNeeded):
        return EngineStatus(
            kind=engine_kind(connection),
            default_model=str(connection.settings.get(OpenAICompatSettings.MODEL_FIELD, "")),
            available=False,
            unreachable_reason=str(engine),
            connection_id=connection_id,
            name=name,
        )
    return engine.status().model_copy(update={"connection_id": connection_id, "name": name})


def engine_kind(connection: Connection) -> str:
    """The engine a connection runs on: the API it speaks."""
    return str(connection.settings.get(API_FIELD, ""))
