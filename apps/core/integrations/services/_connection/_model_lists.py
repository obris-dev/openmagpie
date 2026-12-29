"""`LLMModelLists`: the account's LLM connections' last listed models,
read once, for what a step save asks of a model choice (the one exception
to a report deciding nothing, ARCHITECTURE.md "One truth per fact")."""

from __future__ import annotations

import builtins
from typing import NamedTuple

from openmagpie_schema.connection_reports import ConnectionReport, LLMReport

from ...models import Connection


class ModelNotServed(NamedTuple):
    """A model a step's LLM connection didn't list: that connection's name,
    and another's that lists it (None: none does)."""

    connection_name: str
    served_by: str | None


class LLMModelLists:
    """The account's LLM connections (every one of them), each with its
    kept report (`ConnectionReports.llm_model_lists`)."""

    def __init__(self, lists: builtins.list[tuple[Connection, ConnectionReport | None]]) -> None:
        self._lists = lists

    def not_served(self, connection_id: str | None, model: str) -> ModelNotServed | None:
        """When the connection a step runs on (`connection_id`, None for the
        default) listed models at its last check and `model` isn't one: its
        name and another that lists it. None when it serves `model`, its
        list can't say (`LLMReport.says_serves`), or there's no such
        connection (the step's own refusal says so)."""
        on = next((pair for pair in self._lists if _runs_on(pair[0], connection_id)), None)
        if on is None or not isinstance(on[1], LLMReport) or on[1].says_serves(model) is not False:
            return None
        other = next(
            (
                c
                for c, report in self._lists
                if c is not on[0] and isinstance(report, LLMReport) and report.says_serves(model)
            ),
            None,
        )
        return ModelNotServed(on[0].name, None if other is None else other.name)


def _runs_on(connection: Connection, connection_id: str | None) -> bool:
    """Whether a step naming `connection_id` (None: the default) runs on `connection`."""
    return connection.is_default if connection_id is None else str(connection.id) == connection_id
