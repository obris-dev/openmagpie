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
    """With `nearby`, a kind that can also looks for where its service
    answers when the address given isn't it (an LLM's, `answers_at`)."""

    def __init__(self, settings: ConnectionSettingsBase, *, nearby: bool = False) -> None:
        self.settings = settings
        self.nearby = nearby

    def run(self) -> ConnectionCheckResponse:
        if isinstance(self.settings, OpenBowerSettings):
            return OpenBowerCheckOperation(self.settings).run()
        if isinstance(self.settings, OpenAICompatSettings):
            return OpenAICompatCheckOperation(self.settings, nearby=self.nearby).run()
        raise ValueError(f"no check for connection kind {self.settings.KIND}")
