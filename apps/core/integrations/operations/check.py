"""`ConnectionCheckOperation(settings).run()`: ask the connection's service
whether its settings work, with the check for its settings model
(`_CHECKS`, each its integration's own `ConnectionCheckBase`). Answers what
the service said, as its kind's entry names it (`check_result`), never
raising for a service that says no; settings with no check raise, so a new
kind or API can't be saved unchecked. After a failed check, `suggest_fix`
offers the check's fix, if it has one."""

from __future__ import annotations

from integrations.checks import ConnectionCheckBase
from integrations.openai_compat.operations.check import OpenAICompatCheckOperation
from integrations.openbower.operations.check import OpenBowerCheckOperation
from integrations.slack.operations.check import SlackCheckOperation
from openmagpie_schema.connection_checks import ConnectionCheckResponse
from openmagpie_schema.connection_kinds import check_result_class
from openmagpie_schema.connections import ConnectionSettingsBase

# Every settings model's check (held to every model `CONNECTION_KINDS` names by a test).
_CHECKS: dict[type[ConnectionSettingsBase], type[ConnectionCheckBase]] = {
    check.SETTINGS: check for check in (OpenBowerCheckOperation, OpenAICompatCheckOperation, SlackCheckOperation)
}


class ConnectionCheckOperation:
    def __init__(self, settings: ConnectionSettingsBase) -> None:
        check = _CHECKS.get(type(settings))
        if check is None:
            raise ValueError(f"no check for {type(settings).__name__}: add one to _CHECKS")
        self.settings = settings
        self.check = check(settings)

    def run(self) -> ConnectionCheckResponse:
        result = self.check.run()
        expected = check_result_class(self.settings.KIND)
        if not isinstance(result, expected):
            name = type(self.check).__name__
            raise TypeError(f"{name} answered a {type(result).__name__}, not its kind's {expected.__name__}")
        return result

    def suggest_fix(self, answer: ConnectionCheckResponse) -> ConnectionCheckResponse:
        """A failed `answer` with the check's fix to offer, if it has one."""
        return self.check.suggest_fix(answer)
