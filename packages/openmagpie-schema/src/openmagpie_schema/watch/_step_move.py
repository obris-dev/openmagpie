"""Moving a step: `POST /v1/actions/{id}/move` takes it to another place in
its watch's chain, answering `WatchActionMutationResponse` (the step at its
new rank), or `StepOutOfOrderResponse` when the order it asks for breaks a
step's values."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from ._step_inputs import StepInUseStep


class StepMoveInput(BaseModel):
    """`POST /v1/actions/{id}/move`: `rank` is the step's place once moved
    (0-based, at most the chain's last); the steps between shift by one. A
    step only runs after the steps whose values it takes, and before the
    steps that take its values: a move that breaks that is refused, coded
    `step_out_of_order`. `from_rank`, when sent, is where the client saw the
    step: a move of a step that has since gone elsewhere is refused (409),
    so a list read before another change doesn't send a step somewhere it
    wasn't dropped."""

    rank: int = Field(ge=0)
    from_rank: int | None = Field(default=None, ge=0)

    model_config = {"extra": "ignore"}


class StepOutOfOrderResponse(BaseModel):
    """`POST /v1/actions/{id}/move` refused (400): the step would run before a
    step whose values it takes, or after steps that take its values. `steps`
    are the steps in the way, at their place now (`rank`), so a client can
    point at them; `detail` says it in words. A 400, as the order asked for
    is what's refused: nothing about the chain needs to change for another
    move to pass."""

    error: Literal["step_out_of_order"] = "step_out_of_order"
    detail: str
    steps: list[StepInUseStep] = Field(default_factory=list)
