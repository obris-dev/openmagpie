"""`HttpDeliveryAction`: the shared run for the delivery kinds that send to a
receiver (webhook, bower, slack), as `EngineActionMixin` is for the LLM kinds. Every
one does the same steps: load its typed config, resolve where it sends (its
own target, or its resource's, read at send time), build its body, deliver. A kind supplies
only what differs: `target` (where, how, and the words for its permanent
outcomes), `body`, and `result_for`, and for a receiver that refuses in a
2xx answer, what reads that refusal (`answer_refusal`, which reads the
answer, so its Send a test does too: `test_reads_answer`); the attempt and
its status handling are `_http_delivery`'s. A step's Send a test (`watches.operations.step_test`)
sends through the same `target`, `body` and `result_for`, and reads what the
receiver said of it through `test_reading`.
"""

from __future__ import annotations

import inspect
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, ClassVar

import httpx

from openmagpie_schema.watch_actions import DeliveryConfigBase
from openmagpie_schema.watch_enums import WatchActionRunState
from watches import run_messages
from watches.models import WatchAction

from ._config import load_typed
from ._http_delivery import AnswerRefusalReader, DeliveryMessages, HttpDelivery, deliver
from .protocol import ActionContext, ActionItem, ActionResult, DeliveryAction


class TargetUnavailableError(Exception):
    """Where the step sends can't be sent to (the resource it points at is gone, can't
    be read with this server's key, or no longer passes today's checks); the
    message is the run's."""


@dataclass(frozen=True)
class SendTarget:
    """Where one delivery goes and how: the URL, the method, the headers for
    the exact bytes sent, and the words for its permanent outcomes, which say
    where to fix it (the step, or the resource it points at)."""

    url: str
    method: str
    headers_for: Callable[[bytes], dict[str, str]]
    messages: DeliveryMessages


@dataclass(frozen=True)
class TestReading:
    """What a receiver said of a test send: how many rows it took (None when
    it doesn't count them) and its own words for a refusal."""

    accepted: int | None = None
    detail: str | None = None


class HttpDeliveryAction[C: DeliveryConfigBase](DeliveryAction):
    """A delivery kind that sends to a receiver over HTTP, so it can Send a
    test (`registry.delivery_action_for`). `run` handles instant (one item)
    and digest (N items) alike; a kind overrides `target`, `body` and `result_for`, and
    each raises until it does; one whose receiver says something worth a
    test's answer also reads it (`test_reads_answer`, `test_reading`)."""

    kind: str
    config_class: type[C]
    log_label: ClassVar[str]
    # Whether its Send a test reads the receiver's answer (bounded), for what
    # `test_reading` says of it; else only the status, the body never read.
    test_reads_answer: ClassVar[bool] = False
    # What reads a refusal in a 2xx answer (Slack's `ok: false`), None for a
    # receiver that refuses by status. It reads the answer, so a kind with
    # one reads its test's too (checked as the class is made).
    answer_refusal: ClassVar[AnswerRefusalReader | None] = None

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        if cls.answer_refusal is not None and not cls.test_reads_answer:
            raise TypeError(f"{cls.__name__} reads a refusal in its answer, so it sets test_reads_answer")

    def target(self, config: C, *, account_id: str) -> SendTarget:
        """Where a step with `config` sends, read now. Raises
        `TargetUnavailableError` with the run's message when it can't."""
        raise NotImplementedError(f"{type(self).__name__} must say where it sends")

    def body(
        self, action: WatchAction, items: list[ActionItem], context: ActionContext, *, config: C
    ) -> dict[str, Any]:
        """What's sent for `items` by a step with `config`, as JSON."""
        raise NotImplementedError(f"{type(self).__name__} must build its body")

    def result_for(self, http_status: int, response: httpx.Response | None) -> dict[str, Any]:
        """The run's result from the status and the answer (None when none came back)."""
        raise NotImplementedError(f"{type(self).__name__} must read its answer")

    def test_reading(self, result: dict[str, Any]) -> TestReading:
        """What the receiver said of a test send, from its run result
        (`result_for`'s): the rows it took and its own words for a refusal.
        Nothing, for a kind whose receiver says neither."""
        return TestReading()

    def run(self, action: WatchAction, *, items: list[ActionItem], context: ActionContext) -> ActionResult:
        config = load_typed(action, self.config_class, log_label=self.log_label)
        if config is None:
            # No call was made: a base result, no OutboundCall to log.
            return ActionResult(state=WatchActionRunState.ERRORED, error=run_messages.CONFIG_INVALID)
        try:
            target = self.target(config, account_id=str(action.account_id))
        except TargetUnavailableError as exc:
            return ActionResult(state=WatchActionRunState.ERRORED, error=str(exc))
        delivery = HttpDelivery(
            action_id=str(action.id),
            log_label=self.log_label,
            url=target.url,
            method=target.method,
            headers_for=target.headers_for,
            body=self.body(action, items, context, config=config),
            item_count=len(items),
            messages=target.messages,
            answer_refusal=type(self).answer_refusal,
        )
        return deliver(delivery, self.result_for)


def check_body_signature(action: object) -> None:
    """Raise when an `HttpDeliveryAction`'s `body` can't take the call a run
    and a Send a test make (`body(action, items, context, *, config=...)`):
    a plugin's kind written for an older base fails as it registers, not on
    every run."""
    if not isinstance(action, HttpDeliveryAction):
        return  # only an HTTP delivery is called with its config
    try:
        inspect.signature(action.body).bind(None, [], None, config=None)
    except TypeError as exc:
        raise ValueError(f"{type(action).__name__}.body must take (action, items, context, *, config): {exc}") from exc
