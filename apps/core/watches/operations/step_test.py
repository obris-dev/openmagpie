"""Send a test from a delivery step (a webhook or an OpenBower step: a watch's
step drawer, or `magpie watch action test`; Settings' test of a saved webhook
is `webhook_test`): what that step would send, now, to where it sends,
through the step's own action (`DeliveryAction`: its `target`, as a send
reads it, its `body` and its reading of the answer). The watch's real id and
name, the step's id (a new one for a step not added yet), its delivery (a
digest carries its window, ending now), and its newest item with its map
(`fields`, `columns`) applied: an item field as it is, another step's output
as None (nothing ran). A watch with no items yet sends a sample one
(`sample_payload`'s). Its key is the real `<kind>:<id>` form but new on each
send, never the item's own: a receiver that drops repeats would otherwise
drop the item's real delivery later (an OpenBower test adds a row each
time). Sent and reported by `send_test`, which reads the answer only for a
kind that asks (`test_reads_answer`: OpenBower's rows taken or its refusal);
not recorded as a delivery: nothing ran."""

from __future__ import annotations

import time
from datetime import timedelta
from functools import cached_property
from typing import Any

import ulid
from django.utils import timezone
from pydantic import ValidationError

from common.fields import is_valid_ulid
from feeds.models import FeedItem
from feeds.services import FeedItemService
from openmagpie_schema.watch import StepTestResponse
from openmagpie_schema.watch_actions import DeliveryConfigBase, MissingInput, MissingReason
from watches.actions import registry as action_registry
from watches.actions._delivery_action import DeliveryAction, TargetUnavailableError
from watches.actions.protocol import ActionContext, ActionItem
from watches.delivery_key import delivery_key_of
from watches.models import Watch, WatchAction
from watches.registry import load_config, merge_config
from watches.services import WatchActionService, WatchService
from watches.services.step_inputs import StepInputsService
from watches.services.watches._step_input_checks import step_label

from .send_test import send_test
from .webhook_test import sample_payload


class NoSuchStepError(Exception):
    """A step's test named an `id` that isn't one of the watch's steps of its kind."""

    def __init__(self, kind: str, step_id: str) -> None:
        super().__init__(f"this watch has no {kind} step {step_id}: leave `id` out for a step not added yet")


def delivery_action_for(kind: str) -> DeliveryAction[Any] | None:
    """The action a step of `kind` sends through, the one answer to which
    steps can send a test (both test routes ask it); None for a kind that
    sends nowhere, or one this server doesn't have."""
    try:
        action = action_registry.get(kind)
    except KeyError:
        return None
    return action if isinstance(action, DeliveryAction) else None


def not_testable(kind: str) -> str:
    """What a test from a step of `kind` that sends nowhere is refused with."""
    return f"A {kind} step doesn't send anywhere, so it has no test to send."


def step_test_config(watch: Watch, kind: str, config: dict[str, Any], *, step_id: str | None) -> DeliveryConfigBase:
    """The config a `kind` step's Send a test sends with: `config` checked
    as a save would (shape, policy), its masked secrets restored from step
    `step_id` when given (one of `watch`'s `kind` steps, else
    `NoSuchStepError`), refused for a step not added yet."""
    prior = None
    if step_id:
        try:
            step = WatchActionService(account_id=str(watch.account_id)).get(step_id) if is_valid_ulid(step_id) else None
        except WatchAction.DoesNotExist:
            step = None
        if step is None or step.path_id != watch.initial_path_id or step.kind != kind:
            raise NoSuchStepError(kind, step_id)
        try:
            prior = load_config(step)
        except ValidationError:
            prior = None  # unreadable as saved: nothing to keep a masked secret from
    checked = merge_config(kind, config, prior)
    assert isinstance(checked, DeliveryConfigBase)  # the registry's type for a delivery kind
    return checked


class StepTestOperation:
    """`StepTestOperation(watch, action, config, action_id=...).run()`: send what
    a step of `action`'s kind with `config` on `watch` would send, and say
    what came back. `action` is the kind's (`delivery_action_for`); `config`
    is checked and its masked secrets restored already; `action_id` is the
    step's, or None for one not added yet."""

    def __init__(
        self, watch: Watch, action: DeliveryAction[Any], config: DeliveryConfigBase, *, action_id: str | None = None
    ) -> None:
        self.watch = watch
        self.action = action
        self.config = config
        self.action_id = action_id
        self.account_id = str(watch.account_id)

    @cached_property
    def item_svc(self) -> FeedItemService:
        return FeedItemService(account_id=self.account_id)

    @cached_property
    def watch_svc(self) -> WatchService:
        return WatchService(account_id=self.account_id)

    def run(self) -> StepTestResponse:
        try:
            target = self.action.target(self.config, account_id=self.account_id)
        except TargetUnavailableError as exc:
            return StepTestResponse(ok=False, error=str(exc))
        step = WatchAction(id=self.action_id or ulid.ulid(), account_id=self.account_id, kind=self.action.kind)
        now = timezone.now()
        digest = self.config.is_digest()
        context = ActionContext(
            watch_id=str(self.watch.id),
            watch_name=self.watch.name,
            delivery=self.config.delivery,
            window_since=now - timedelta(seconds=self.config.digest_interval_seconds) if digest else None,
            window_until=now if digest else None,
        )
        newest = self._newest_item()
        item, missing = self._as_taken_in(newest) if newest is not None else self._sample_item()
        body = self.action.body(step, [item], context)
        answer = send_test(target, body, reader=self.action, log_label=f"{self.action.log_label} test")
        return answer.model_copy(update={"missing": missing, "went_empty": self._went_empty(missing)})

    def _went_empty(self, missing: list[MissingInput]) -> list[str]:
        """`missing` in words (`went_empty`): a line per step its inputs come
        from, each step named from its own row. One read, of just those
        steps, and only when there are any."""
        if not missing:
            return []
        by_step: dict[str, list[str]] = {}
        for each in missing:
            if each.reason != MissingReason.NOT_RUN:
                raise ValueError(f"a test runs no other step, so no input is missing for {each.reason!r}")
            by_step.setdefault(each.step, []).append(each.key)
        givers = WatchActionService(account_id=self.account_id).in_watch(str(self.watch.id), by_step)
        return [_went_empty_line(keys, givers.get(step_id)) for step_id, keys in by_step.items()]

    def _newest_item(self) -> FeedItem | None:
        """The watch's newest item across its feeds (by id, as within a feed);
        None when it has none yet. Two queries whatever the number of feeds:
        each feed's newest id by one index seek, then that one row."""
        newest_ids = self.item_svc.newest_item_ids(self.watch_svc.feed_ids(self.watch))
        if not newest_ids:
            return None
        newest = max(newest_ids.values())
        return self.item_svc.get_many([newest]).get(newest)

    def _as_taken_in(self, item: FeedItem) -> tuple[ActionItem, list[MissingInput]]:
        """`item` as the step takes it in, and the other steps' outputs it went without."""
        taken = StepInputsService.item_inputs(self.config.input_map(), item.data)
        return ActionItem(
            data=item.data,
            key=_test_key(item.source_kind),
            source_label=item.source_label,
            source_kind=item.source_kind,
            source_meta=item.source_meta,
            inputs=taken.inputs,
        ), taken.missing

    def _sample_item(self) -> tuple[ActionItem, list[MissingInput]]:
        """The sample item Settings' test sends, as the step takes it in, and
        the other steps' outputs it went without."""
        sample = sample_payload().items[0]
        taken = StepInputsService.item_inputs(self.config.input_map(), sample.item)
        return ActionItem(
            data=sample.item,
            key=_test_key(sample.source.kind),
            source_label=sample.source.label,
            source_kind=sample.source.kind,
            inputs=taken.inputs,
        ), taken.missing


# How many keys a `went_empty` line names before it counts the rest.
WENT_EMPTY_NAMED = 3


def _went_empty_line(keys: list[str], giver: WatchAction | None) -> str:
    """'c_company and c_role went out empty: Step 2 (extract) fills them when
    the watch runs.' `giver`, the step they come from, is None for one no
    longer in the watch."""
    named = keys[:WENT_EMPTY_NAMED]
    rest = len(keys) - len(named)
    if rest:
        listed = f"{', '.join(named)} and {rest} more"
    elif len(named) > 1:
        listed = f"{', '.join(named[:-1])} and {named[-1]}"
    else:
        listed = named[0]
    label = step_label(giver.rank, str(giver.kind)) if giver is not None else "Another step"
    them = "it" if len(keys) == 1 else "them"
    return f"{listed} went out empty: {label} fills {them} when the watch runs."


def _test_key(source_kind: str) -> str:
    """A test item's key: the real `<kind>:<id>` form, marked as a test and new
    on each send (so a test row in OpenBower reads as one, and a receiver that
    drops repeats still takes the next test)."""
    return delivery_key_of(source_kind, f"test-{time.time_ns()}")
