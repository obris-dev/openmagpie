"""What every connection check is: `ConnectionCheckBase`, one per settings
model (`SETTINGS`), built from the settings alone and timed around its own
`_check`: the service's verdict on them and what it learned. After a failed
check, `suggest_fix` offers a fix when the check has one. The checks live in
their integrations; `operations/check.py` picks one by settings model."""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from typing import ClassVar

from openmagpie_schema.connection_checks import ConnectionCheckResponse
from openmagpie_schema.connections import ConnectionSettingsBase


class ConnectionCheckBase[S: ConnectionSettingsBase](ABC):
    """`Check(settings).run()`: what the service said of `settings` (the
    class its kind's entry names, `check_result`), never raising for a
    service that says no, with how long it took."""

    SETTINGS: ClassVar[type[ConnectionSettingsBase]]

    def __init__(self, settings: S) -> None:
        self.settings = settings

    def run(self) -> ConnectionCheckResponse:
        started = time.monotonic()
        result = self._check()
        return result.model_copy(update={"duration_ms": int((time.monotonic() - started) * 1000)})

    def suggest_fix(self, answer: ConnectionCheckResponse) -> ConnectionCheckResponse:
        """A failed `answer` with a fix to offer the person fixing it, when
        this check has one; the verdict never changes. None here."""
        return answer

    @abstractmethod
    def _check(self) -> ConnectionCheckResponse: ...
