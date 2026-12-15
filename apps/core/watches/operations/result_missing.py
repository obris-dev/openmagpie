"""Record what a run's item went without (`missing`) on its result, after
`run()`: the drain's one run (`with_missing`) and a digest batch's runs, each
its own (`missing_by_run`, which `complete_batch` writes). A key the operations
layer owns, added after `enforce_result_schema` on purpose: a kind's result
schema never sees it. Never on a FAILED run.
"""

from __future__ import annotations

import dataclasses

from openmagpie_schema.watch_actions import MissingInput, result_with_missing
from openmagpie_schema.watch_enums import WatchActionRunState
from watches.actions.protocol import ActionResult
from watches.models import WatchActionRun
from watches.services.step_inputs import RunInputs


def with_missing(result: ActionResult, missing: list[MissingInput]) -> ActionResult:
    """`result` with the run's own `missing` inputs on it (its item's, from
    `StepInputsService.for_run`); unchanged when it went without none, when
    FAILED (it's retried, and records them when it finishes, as a digest
    batch's runs do), or when it has no result to carry them (a blocked send
    ends ERRORED with none: its kind's result model can't read one holding
    only `missing`)."""
    if not missing or result.state == WatchActionRunState.FAILED or not result.result:
        return result
    return dataclasses.replace(result, result=result_with_missing(result.result, missing))


def missing_by_run(runs: list[WatchActionRun], step_inputs: RunInputs) -> dict[str, list[MissingInput]]:
    """Each run's own `missing` inputs (its item's), for the runs that have any."""
    by_run = {str(run.id): step_inputs[str(run.feed_item_id)].missing for run in runs}
    return {run_id: missing for run_id, missing in by_run.items() if missing}
