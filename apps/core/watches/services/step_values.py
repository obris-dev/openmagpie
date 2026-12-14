"""What a delivery step can send (`GET /v1/actions/<id>/values`).

The item's fields come from the source kinds the watch's feeds hold (each
kind's declared payload, the same list OpenBower's columns are picked from);
the steps' values from the chain's configs (`offered_fields`). Reads only:
the watch's feeds and their sources, and the chain (at most PATH_MAX_ACTIONS
rows), never an item or a run.
"""

from __future__ import annotations

from functools import cached_property

from openmagpie_schema.watch import ItemFieldOption, StepFieldsOption, StepValuesResponse
from watches.models import WatchAction

from ._bower_errors import NoItemFields
from .bower_connect import BowerConnectService
from .watches import WatchActionService, WatchService
from .watches._refs import chain_steps


class StepValuesService:
    """Account-scoped: the values a step's value map can name."""

    def __init__(self, *, account_id: str) -> None:
        if not account_id:
            raise ValueError("StepValuesService requires account_id")
        self.account_id = account_id

    @cached_property
    def _watches(self) -> WatchService:
        return WatchService(account_id=self.account_id)

    @cached_property
    def _actions(self) -> WatchActionService:
        return WatchActionService(account_id=self.account_id)

    def options(self, action: WatchAction, /) -> StepValuesResponse:
        """The item's fields and every OTHER step of the watch with values to
        give, in chain order."""
        watch = self._watches.get(self._watches.watch_id_for_path(str(action.path_id)))
        try:
            columns = BowerConnectService(account_id=self.account_id).columns_for(watch)
        except NoItemFields:
            columns = []  # no feeds or sources yet: no item fields to offer
        steps = [
            StepFieldsOption(step=step.id, rank=rank, kind=step.kind, fields=step.config.offered_fields())
            for rank, step in enumerate(chain_steps(self._actions.list_for_path(str(action.path_id))))
            if step.id != str(action.id)
            and step.id is not None
            and step.config is not None
            and step.config.offered_fields()
        ]
        return StepValuesResponse(
            item=[ItemFieldOption(field=column.field, label=column.label) for column in columns], steps=steps
        )
