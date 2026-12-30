"""`ConnectionCheckOperation(settings).run()`: ask the connection's service
whether its settings work, with the kind's own check. Answers what the
service said (`ConnectionCheckResponse`), never raising for a service that
says no; a kind with no check raises, so a new kind can't be saved
unchecked."""

from __future__ import annotations

from integrations.openai_compat.operations.check import OpenAICompatCheckOperation
from integrations.openbower.operations.check import OpenBowerCheckOperation
from integrations.slack.operations.check import SlackCheckOperation
from openmagpie_schema.connections import (
    ConnectionCheckResponse,
    ConnectionSettingsBase,
    OpenAICompatSettings,
    OpenBowerSettings,
)
from openmagpie_schema.slack import SlackSettings


class ConnectionCheckOperation:
    """With `nearby`, a kind that can also looks for where its service
    answers when the address given isn't it (an LLM's, `answers_at`). With
    `service_id`, which of its service's accounts a saved connection is (its
    report's), a kind whose service has several refuses settings for
    another (a Slack workspace's)."""

    def __init__(
        self, settings: ConnectionSettingsBase, *, nearby: bool = False, service_id: str | None = None
    ) -> None:
        self.settings = settings
        self.nearby = nearby
        self.service_id = service_id

    def run(self) -> ConnectionCheckResponse:
        if isinstance(self.settings, OpenBowerSettings):
            return OpenBowerCheckOperation(self.settings).run()
        if isinstance(self.settings, OpenAICompatSettings):
            return OpenAICompatCheckOperation(self.settings, nearby=self.nearby).run()
        if isinstance(self.settings, SlackSettings):
            return SlackCheckOperation(self.settings, workspace_id=self.service_id).run()
        raise ValueError(f"no check for connection kind {self.settings.KIND}")
