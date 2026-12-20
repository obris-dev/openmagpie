"""The checks a chain change runs on its steps' input maps, over the chain it
already holds, never by querying stored configs (`StepInputsService` reads
them; these only judge).

A step's input map names, under each key, an item field or another step's
output (`{"step": <id>, "field": <name>}`, one of that step's
`output_fields`). An output must belong to a step of the same watch that has
that field (wherever it sits: a later step's output is None at run time, with
the reason), and a step another one takes outputs from can't be removed or
lose that field. Pure functions over the chain: the chain service, the watch
serializer and the step views use them.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from pydantic import ValidationError

from common.pydantic_errors import loc_to_path
from openmagpie_schema.watch_actions import StepOutput, WatchActionConfigBase, step_outputs
from watches.models import WatchAction
from watches.policy import PolicyError
from watches.registry import load_config


@dataclass(frozen=True)
class ChainStep:
    """One step as the checks see it: its id (None for one not saved yet),
    kind and config (None when it doesn't read: it takes and gives nothing)."""

    id: str | None
    kind: str
    config: WatchActionConfigBase | None


class StepInputError(PolicyError):
    """One step of a whole-chain save refused: it takes an output no step of
    the watch gives, or its saved webhook is gone. `index` is the step's
    place in the chain, `path` the key in its config (`fields.company`,
    `webhook_id`), so a form can put the message under it."""

    def __init__(self, message: str, *, index: int, path: str) -> None:
        super().__init__(message)
        self.index = index
        self.path = path

    def errors(self) -> dict[str, list[str]]:
        """The refusal as a step's config errors read, under the input's own
        key (`{"fields.company": [message]}`): one shape for every save path."""
        return {self.path: [str(self)]}


# How many of the steps in the way a refused removal names (the first): enough
# for a line; its message counts the rest, like a feed in use.
STEPS_NAMED_IN_REFUSAL = 5


class StepInUseError(RuntimeError):
    """Removing a step another one takes outputs from. Mapped to a 409
    `step_in_use`; its message names the first steps that use it and counts
    the rest (user copy), and `takers` holds the named ones (their place in
    the chain and the step)."""

    def __init__(self, message: str, *, takers: list[tuple[int, ChainStep]]) -> None:
        super().__init__(message)
        self.takers = takers


def step_config(row: WatchAction) -> WatchActionConfigBase | None:
    """A saved step's config, or None when it doesn't read (a kind no longer
    registered, a config the model no longer takes). Not logged here: it's
    read on every chain change and run, and the run that loads it logs it."""
    try:
        return load_config(row)
    except (ValidationError, ValueError, KeyError):
        return None


def chain_steps(steps: Sequence[WatchAction]) -> list[ChainStep]:
    """Saved steps as the checks see them: the chain."""
    return [ChainStep(id=str(step.id), kind=str(step.kind), config=step_config(step)) for step in steps]


def step_label(index: int, kind: str) -> str:
    """A step as a message names it: "Step 4 (webhook)"."""
    return f"Step {index + 1} ({kind})"


def problem(chain: Sequence[ChainStep]) -> StepInputError | None:
    """The first output a step in `chain` takes that no step of it gives: a
    whole chain's check (a whole-watch save, where every step is sent)."""
    for index in range(len(chain)):
        if (found := _step_problem(chain, index)) is not None:
            return found
    return None


def _step_problem(chain: Sequence[ChainStep], index: int) -> StepInputError | None:
    """The first output of another step that `chain[index]` takes and can't
    have (`_taken_output_problem`), refused at that entry of its map. Any
    step of the watch may give it, wherever it sits: one later in the chain
    gives None until it runs."""
    step = chain[index]
    if step.config is None:
        return None  # settings this server can't read: nothing here to judge
    # Every step that could give an output, by id, with its place in the chain.
    givers = {other.id: (place, other) for place, other in enumerate(chain) if other.id is not None}
    for key, ref in step_outputs(step.config.input_map()).items():
        if problem := _taken_output_problem(step, ref, givers):
            path = loc_to_path((step.config.INPUT_MAP_FIELD, key))  # the grammar Pydantic's errors use
            return StepInputError(problem, index=index, path=path)
    return None


def _taken_output_problem(step: ChainStep, ref: StepOutput, givers: dict[str, tuple[int, ChainStep]]) -> str | None:
    """What's wrong with `step` taking `ref`, or None: its own output, a step
    that isn't in the watch, or a field that step doesn't give."""
    if ref.step == step.id:
        return "a step can't take its own output"
    if ref.step not in givers:
        return f"takes {ref.field!r} from a step that isn't in this watch"
    place, giver = givers[ref.step]
    gives = giver.config.output_fields() if giver.config is not None else []
    if ref.field not in gives:
        return f"{step_label(place, giver.kind)} has no field {ref.field!r}"
    return None


def check_add(steps: Sequence[WatchAction], kind: str, config: WatchActionConfigBase, insert_at: int) -> None:
    """Refuse a new step (`config`, going in at `insert_at` among `steps`) that
    takes an output no step of the chain gives (StepInputError). Only the new
    step is judged: a problem elsewhere isn't this change's."""
    chain = chain_steps(steps)
    chain.insert(insert_at, ChainStep(id=None, kind=kind, config=config))
    if (found := _step_problem(chain, insert_at)) is not None:
        raise found


def check_edit(steps: Sequence[WatchAction], step: WatchAction, config: WatchActionConfigBase) -> None:
    """Refuse an edit of `step` (to `config`) that takes an output no step
    gives (StepInputError, at its own input), or drops an output another step
    takes (PolicyError naming the steps that take it). Only what this edit
    changes is judged: a problem elsewhere isn't this change's, and a field
    the step never gave isn't one this edit removes."""
    step_id = str(step.id)
    chain = [
        ChainStep(id=step_id, kind=str(step.kind), config=config) if one.id == step_id else one
        for one in chain_steps(steps)
    ]
    index = next((i for i, one in enumerate(chain) if one.id == step_id), None)
    if index is None:
        return  # removed meanwhile: its save finds no row
    if (found := _step_problem(chain, index)) is not None:
        raise found
    before = step_config(step)
    removed = set(before.output_fields() if before is not None else []) - set(config.output_fields())
    broken = [
        step_label(i, other.kind)
        for i, other in enumerate(chain)
        if other.config is not None
        and any(ref.step == step_id and ref.field in removed for ref in step_outputs(other.config.input_map()).values())
    ]
    if broken:
        verb = "takes" if len(broken) == 1 else "take"
        raise PolicyError(f"{', '.join(broken)} {verb} a field this edit removes; change it first")


def users_of(step_id: str, chain: Sequence[ChainStep]) -> list[tuple[int, ChainStep]]:
    """The OTHER steps in `chain` that take an output of `step_id`, with their
    place (a reference to itself, saved before those were refused, doesn't
    keep a step from going)."""
    return [
        (index, step)
        for index, step in enumerate(chain)
        if step.id != step_id
        and step.config is not None
        and any(ref.step == step_id for ref in step_outputs(step.config.input_map()).values())
    ]


def refuse_removal(step_id: str, chain: Sequence[ChainStep]) -> None:
    """Raise StepInUseError when another step of `chain` takes an output of
    `step_id`, naming those steps."""
    if users := users_of(step_id, chain):
        named = users[:STEPS_NAMED_IN_REFUSAL]
        labels = ", ".join(step_label(index, step.kind) for index, step in named)
        if len(users) > len(named):
            labels = f"{labels} and {len(users) - len(named)} more"
        verb = "takes" if len(users) == 1 else "take"
        raise StepInUseError(f"{labels} {verb} values from this step; change it first", takers=named)
