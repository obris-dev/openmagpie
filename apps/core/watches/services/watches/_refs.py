"""A chain's step values: every one a delivery maps must name a step of the
same watch that offers that field (`{"step": <id>, "field": <name>}`).

Where the step sits doesn't matter (moving steps never re-checks): a value
whose step hasn't run for an item is sent null, with the reason on the run.
Checked in Python over the chain the mutation already holds (at most
PATH_MAX_ACTIONS rows), never by querying into stored configs: on add, edit
and whole-chain save (`step_value_problem`), and on remove, which is refused
while another step maps a value from it (`users_of`). Split from `_actions.py`
to keep it under the length cap.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from pydantic import ValidationError

from openmagpie_schema.watch_actions import DeliveryConfigBase, WatchActionConfigBase, step_values
from watches.models import WatchAction
from watches.policy import PolicyError
from watches.registry import load_config


@dataclass(frozen=True)
class ChainStep:
    """One step as the checks see it: its id (None for one not saved yet),
    kind and config."""

    id: str | None
    kind: str
    config: WatchActionConfigBase | None


class StepValueError(PolicyError):
    """A delivery maps a value no step of the watch offers. `index` is the
    delivery's place in the chain, `path` the value's key in its config
    (`fields.company`), so a form can put the message under it."""

    def __init__(self, message: str, *, index: int, path: str) -> None:
        super().__init__(message)
        self.index = index
        self.path = path


class StepInUseError(RuntimeError):
    """Removing a step another one maps values from. Mapped to a 409; its
    message names the steps that use it (user copy)."""


def chain_steps(rows: Sequence[WatchAction]) -> list[ChainStep]:
    """The saved rows as the checks see them. A row whose config doesn't read
    (a kind no longer registered) offers and maps nothing."""
    return [ChainStep(id=str(row.id), kind=str(row.kind), config=_config(row)) for row in rows]


def _config(row: WatchAction) -> WatchActionConfigBase | None:
    try:
        return load_config(row)
    except (ValidationError, ValueError, KeyError):
        return None


def step_label(index: int, kind: str) -> str:
    """A step as a message names it: "Step 4 (webhook)"."""
    return f"Step {index + 1} ({kind})"


def step_value_problem(chain: Sequence[ChainStep]) -> StepValueError | None:
    """The first value a delivery in `chain` maps that no step of it offers."""
    offered = {step.id: (index, step) for index, step in enumerate(chain) if step.id is not None}
    for index, step in enumerate(chain):
        if not isinstance(step.config, DeliveryConfigBase):
            continue
        for key, ref in step_values(step.config.value_map()).items():
            path = f"{step.config.VALUE_MAP_FIELD}.{key}"
            source = offered.get(ref.step)
            if source is None:
                return StepValueError(f"no step {ref.step} in this watch", index=index, path=path)
            source_index, source_step = source
            fields = source_step.config.offered_fields() if source_step.config is not None else []
            if ref.field not in fields:
                label = step_label(source_index, source_step.kind)
                return StepValueError(f"{label} has no field {ref.field!r}", index=index, path=path)
    return None


def users_of(step_id: str, chain: Sequence[ChainStep]) -> list[str]:
    """The steps in `chain` that map a value from `step_id`, as labels."""
    return [
        step_label(index, step.kind)
        for index, step in enumerate(chain)
        if isinstance(step.config, DeliveryConfigBase)
        and any(ref.step == step_id for ref in step_values(step.config.value_map()).values())
    ]


def refuse_if_used(step_id: str, chain: Sequence[ChainStep]) -> None:
    """Raise StepInUseError when another step of `chain` maps a value from
    `step_id`, naming those steps."""
    if users := users_of(step_id, chain):
        raise StepInUseError(f"{', '.join(users)} sends values from this step; change it first")
