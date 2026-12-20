"""What a save of one step checks before the resource it points at: room in
the chain and the place a new step takes (`check_new_step`), or an edit's
settings merged over the step's own (`check_step_edit`), and the step's
inputs given by the chain. Over the chain the caller read, never a query.

`WatchActionService.add` / `set_config` run them, then check the resource;
the OpenBower connect runs them before the signal the step will point at
exists, so it refuses what the save would, before anything is made.
"""

from __future__ import annotations

from collections.abc import Sequence

from openmagpie_schema.watch import WatchActionInput
from openmagpie_schema.watch_actions import WatchActionConfigBase
from watches.models import WatchAction
from watches.policy import enforce_kind_unchanged
from watches.registry import load_config, merge_config

from ._chain_place import insert_place, refuse_full
from ._step_input_checks import check_add, check_edit


def check_new_step(chain: Sequence[WatchAction], kind: str, config: WatchActionConfigBase, rank: int | None) -> int:
    """Where a new step (`config`, already merged) goes in `chain`: at
    `rank`, else last. Refused for a full chain (`ChainFullError`) or an
    input no step gives (`StepInputError`)."""
    refuse_full(len(chain))
    insert_at = insert_place(len(chain), rank)
    check_add(chain, kind, config, insert_at)
    return insert_at


def check_step_edit(chain: Sequence[WatchAction], action: WatchAction, spec: WatchActionInput) -> WatchActionConfigBase:
    """`spec`'s settings merged over `action`'s own (shape, policy, a masked
    secret restored), as its save writes them. Refused for another kind, a
    setting the policy refuses, an input no step gives, or an output another
    step takes going away."""
    enforce_kind_unchanged(str(action.id), str(action.kind), spec.kind)
    merged = merge_config(spec.kind, spec.config.model_dump(mode="json"), load_config(action))
    check_edit(chain, action, merged)
    return merged
