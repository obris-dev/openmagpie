"""The checks a chain change runs on its steps' input maps, over the chain it
already holds, never by querying stored configs (`StepInputsService` reads
them; these only judge).

A step's input map names, under each key, an item field or another step's
output (`{"step": <id>, "field": <name>}`, one of that step's
`output_fields`). An output must belong to a step of the same watch that has
that field and runs BEFORE the step that takes it (one rule for every chain
change: an add, an edit, a whole-watch save, a move), and a step another one
takes outputs from can't be removed, lose that field, or move below it. Pure
functions over the chain: the chain service, the watch serializer and the step
views use them.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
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


# How many of the steps in the way a refusal names (the first): enough for a
# line; its message counts the rest, like a feed in use.
STEPS_NAMED_IN_REFUSAL = 5


class StepOrderError(PolicyError):
    """A move refused: it would put a step above a step whose values it
    takes, or below a step that takes its values. Mapped to a 400
    `StepOutOfOrderResponse` (a move's body has no config to put it under);
    its message names the steps (user copy), and `steps` holds them (their
    place in the chain now, and the step)."""

    def __init__(self, message: str, *, steps: list[tuple[int, ChainStep]]) -> None:
        super().__init__(message)
        self.steps = steps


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


def gives_before(giver_place: int, taker_place: int) -> bool:
    """The order rule: a step takes values only from a step above it. Every
    check of a chain change and the fields lists (`StepInputsService`) ask it."""
    return giver_place < taker_place


def _named(labels: Sequence[str]) -> tuple[str, bool]:
    """Steps as a refusal names them: the first `STEPS_NAMED_IN_REFUSAL`,
    then how many more; and whether that's more than one."""
    shown = ", ".join(labels[:STEPS_NAMED_IN_REFUSAL])
    if len(labels) > STEPS_NAMED_IN_REFUSAL:
        shown = f"{shown} and {len(labels) - STEPS_NAMED_IN_REFUSAL} more"
    return shown, len(labels) > 1


# How a refusal numbers a step in `chain` (its place there, by default).
Label = Callable[[int, ChainStep], str]


def _place_label(place: int, step: ChainStep) -> str:
    return step_label(place, step.kind)


def problem(chain: Sequence[ChainStep]) -> StepInputError | None:
    """The first output a step in `chain` takes that no step of it gives: a
    whole chain's check (a whole-watch save, where every step is sent)."""
    for index in range(len(chain)):
        if (found := _step_problem(chain, index)) is not None:
            return found
    return None


def _step_problem(chain: Sequence[ChainStep], index: int, label: Label = _place_label) -> StepInputError | None:
    """The first output of another step that `chain[index]` takes and can't
    have (`_taken_output_problem`), refused at that entry of its map: a step
    above it in the chain gives it."""
    step = chain[index]
    if step.config is None:
        return None  # settings this server can't read: nothing here to judge
    # Every step that could give an output, by id, with its place in the chain.
    givers = {other.id: (place, other) for place, other in enumerate(chain) if other.id is not None}
    for key, ref in step_outputs(step.config.input_map()).items():
        if problem := _taken_output_problem(step, index, ref, givers, label):
            path = loc_to_path((step.config.INPUT_MAP_FIELD, key))  # the grammar Pydantic's errors use
            return StepInputError(problem, index=index, path=path)
    return None


def _taken_output_problem(
    step: ChainStep, index: int, ref: StepOutput, givers: dict[str, tuple[int, ChainStep]], label: Label
) -> str | None:
    """What's wrong with `step` (at `index`) taking `ref`, or None: its own
    output, a step that isn't in the watch, a field that step doesn't give, or
    a step that runs after it (its value isn't there yet when this one runs).
    `label` names the giver as the person sees it."""
    if ref.step == step.id:
        return "a step can't take its own output"
    if ref.step not in givers:
        return f"takes {ref.field!r} from a step that isn't in this watch"
    place, giver = givers[ref.step]
    gives = giver.config.output_fields() if giver.config is not None else []
    if ref.field not in gives:
        return f"{label(place, giver)} has no field {ref.field!r}"
    if not gives_before(place, index):
        return (
            f"{label(place, giver)} runs after this step, so its {ref.field!r} isn't there yet: "
            "move this step below it, or send another field"
        )
    return None


def check_add(steps: Sequence[WatchAction], kind: str, config: WatchActionConfigBase, insert_at: int) -> None:
    """Refuse a new step (`config`, going in at `insert_at` among `steps`) that
    takes an output no step of the chain gives (StepInputError). Only the new
    step is judged: a problem elsewhere isn't this change's."""
    chain = chain_steps(steps)
    chain.insert(insert_at, ChainStep(id=None, kind=kind, config=config))

    def as_now(place: int, step: ChainStep) -> str:  # the steps after it as numbered before it goes in
        return step_label(place - 1 if place > insert_at else place, step.kind)

    if (found := _step_problem(chain, insert_at, as_now)) is not None:
        raise found


def check_edit(steps: Sequence[WatchAction], step: WatchAction, config: WatchActionConfigBase) -> None:
    """Refuse an edit of `step` (to `config`) that takes an output no step
    gives (StepInputError, at its own input), or drops an output another step
    takes (PolicyError naming the steps that take it). The edited step is
    judged whole (every input it sends, one it already had included), and so
    are the steps that take a field it removes: a problem at another step
    isn't this change's, and a field the step never gave isn't one this edit
    removes."""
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


def check_move(chain: Sequence[ChainStep], from_index: int, to_index: int) -> None:
    """Refuse moving the step at `from_index` of `chain` (the chain as it is)
    to `to_index` when it would then run before a step whose values it takes,
    or after a step that takes its values (StepOrderError). Only the order
    this move changes is judged: a problem elsewhere isn't this change's. The
    message numbers each step by its place now, as the person sees the list."""
    moved = chain[from_index]
    if moved.id is None:
        raise ValueError("check_move: a move is of a saved step")
    order = [step for i, step in enumerate(chain) if i != from_index]
    order.insert(to_index, moved)
    new_place = {step.id: i for i, step in enumerate(order)}
    now = {step.id: i for i, step in enumerate(chain)}
    label = {step.id: step_label(i, step.kind) for i, step in enumerate(chain)}
    if moved.config is not None:
        for ref in step_outputs(moved.config.input_map()).values():
            if ref.step in new_place and ref.step != moved.id and not gives_before(new_place[ref.step], to_index):
                # Nothing goes above the first place, so there the way is to change what it sends.
                move_it_first = f"move {label[ref.step]} up first, or " if to_index > 0 else ""
                raise StepOrderError(
                    f"{label[moved.id]} takes {ref.field!r} from {label[ref.step]}, which has to run before it: "
                    f"{move_it_first}change what {label[moved.id]} sends",
                    steps=[(now[ref.step], chain[now[ref.step]])],
                )
    takers = [(i, step) for i, step in users_of(moved.id, chain) if not gives_before(to_index, new_place[step.id])]
    if takers:
        names, several = _named([label[step.id] for _, step in takers])
        verb, them, they_send = ("take", "them", "they send") if several else ("takes", "it", "it sends")
        raise StepOrderError(
            f"{names} {verb} values from {label[moved.id]}, which has to run before {them}: "
            f"change what {they_send} first",
            steps=takers[:STEPS_NAMED_IN_REFUSAL],
        )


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
        names, several = _named([step_label(index, step.kind) for index, step in users])
        verb = "take" if several else "takes"
        raise StepInUseError(
            f"{names} {verb} values from this step; change it first", takers=users[:STEPS_NAMED_IN_REFUSAL]
        )
