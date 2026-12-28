"""`ConnectionCheckOperation(settings).run()`: ask the connection's service
whether its settings work, with the kind's own check. Answers what the
service said (`ConnectionCheckResponse`), never raising for a service that
says no; a kind with no check raises, so a new kind can't be saved
unchecked."""

from __future__ import annotations

from integrations.openai_compat.operations.check import OpenAICompatCheckOperation
from integrations.openbower.operations.check import OpenBowerCheckOperation
from openmagpie_schema.connections import (
    ConnectionCheckResponse,
    ConnectionSettingsBase,
    OpenAICompatSettings,
    OpenBowerSettings,
)


class ConnectionCheckOperation:
    def __init__(self, settings: ConnectionSettingsBase) -> None:
        self.settings = settings

    def run(self) -> ConnectionCheckResponse:
        if isinstance(self.settings, OpenBowerSettings):
            return OpenBowerCheckOperation(self.settings).run()
        if isinstance(self.settings, OpenAICompatSettings):
            return OpenAICompatCheckOperation(self.settings).run()
        raise ValueError(f"no check for connection kind {self.settings.KIND}")
