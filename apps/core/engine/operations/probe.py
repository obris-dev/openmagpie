"""How an account's LLM connection is doing: a call to its server, or why it
can't be used, said the same way (`EngineStatus`). The one probe
`/v1/engines` and `manage.py engine_status` use."""

from __future__ import annotations

from integrations.models import Connection
from integrations.services import ConnectionNeeded, ConnectionService
from openmagpie_schema.connections import API_FIELD, ConnectionKind, OpenAICompatSettings
from openmagpie_schema.engine import EngineStatus

from .. import registry


class LLMProbeOperation:
    """The account's LLM connection, probed. `status()` never raises: an
    unreachable server or a connection that can't be used (its key
    unreadable, its address blocked) is `available=False` with the reason."""

    def __init__(self, *, account_id: str) -> None:
        self.svc = ConnectionService(account_id=account_id)
        self.connection = self.svc.find_by_kind(ConnectionKind.LLM)

    def status(self) -> EngineStatus | None:
        """The connection's status, or None when the account has none."""
        connection = self.connection
        if connection is None:
            return None
        connection_id = str(connection.id)
        try:
            engine = registry.engine_of(self.svc.usable_of(connection).settings)
        except ConnectionNeeded as exc:
            return EngineStatus(
                kind=engine_kind(connection),
                default_model=str(connection.settings.get(OpenAICompatSettings.MODEL_FIELD, "")),
                available=False,
                unreachable_reason=str(exc),
                connection_id=connection_id,
            )
        return engine.status().model_copy(update={"connection_id": connection_id})


def engine_kind(connection: Connection) -> str:
    """The engine a connection runs on: the API it speaks."""
    return str(connection.settings.get(API_FIELD, ""))
