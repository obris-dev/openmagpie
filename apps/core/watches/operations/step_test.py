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
time). Sent and reported by `send_test`; not recorded as a delivery: nothing
ran."""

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
from openmagpie_schema.watch_actions import DeliveryConfigBase
from watches.actions import registry as action_registry
from watches.actions._delivery_action import DeliveryAction, TargetUnavailableError
from watches.actions.protocol import ActionContext, ActionItem
from watches.delivery_key import delivery_key_of
from watches.models import Watch, WatchAction
from watches.registry import load_config, merge_config
from watches.services import WatchActionService, WatchService
from watches.services.step_inputs import StepInputsService

from .webhook_test import sample_payload, send_test


class NoSuchStepError(Exception):
    """A step's test named an `id` that isn't one of the watch's steps of its kind."""

    def __init__(self, kind: str, step_id: str) -> None:
        super().__init__(f"this watch has no {kind} step {step_id}: leave `id` out for a step not added yet")


def delivery_action(kind: str) -> DeliveryAction[Any]:
    """The action a step of `kind` sends through. Raises for a kind that
    doesn't send anywhere: a test of one is refused before it gets here."""
    action = action_registry.get(kind)
    if not isinstance(action, DeliveryAction):
        raise TypeError(f"a {kind} step doesn't send anywhere: there's nothing to test")
    return action


def is_testable(kind: str) -> bool:
    """Whether a step of `kind` sends anywhere (a delivery kind) and so can send a test."""
    try:
        return isinstance(action_registry.get(kind), DeliveryAction)
    except KeyError:
        return False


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
    """`StepTestOperation(watch, kind, config, action_id=...).run()`: send what a
    `kind` step with `config` on `watch` would send, and say what came back.
    `config` is checked and its masked secrets restored already; `action_id`
    is the step's, or None for one not added yet."""

    def __init__(self, watch: Watch, kind: str, config: DeliveryConfigBase, *, action_id: str | None = None) -> None:
        self.watch = watch
        self.action = delivery_action(kind)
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
        item = self._as_taken_in(newest) if newest is not None else self._sample_item()
        return send_test(self.action, target, self.action.body(step, [item], context))

    def _newest_item(self) -> FeedItem | None:
        """The watch's newest item across its feeds (by id, as within a feed);
        None when it has none yet. Two queries whatever the number of feeds:
        each feed's newest id by one index seek, then that one row."""
        newest_ids = self.item_svc.newest_item_ids(self.watch_svc.feed_ids(self.watch))
        if not newest_ids:
            return None
        newest = max(newest_ids.values())
        return self.item_svc.get_many([newest]).get(newest)

    def _as_taken_in(self, item: FeedItem) -> ActionItem:
        """`item` as the step takes it in, under a key new on each send."""
        return ActionItem(
            data=item.data,
            key=delivery_key_of(item.source_kind, f"test-{time.time_ns()}"),
            source_label=item.source_label,
            source_kind=item.source_kind,
            source_meta=item.source_meta,
            inputs=StepInputsService.item_inputs(self.config.input_map(), item.data).inputs,
        )

    def _sample_item(self) -> ActionItem:
        """The sample item Settings' test sends, as the step takes it in."""
        sample = sample_payload().items[0]
        return ActionItem(
            data=sample.item,
            key=sample.key,
            source_label=sample.source.label,
            source_kind=sample.source.kind,
            inputs=StepInputsService.item_inputs(self.config.input_map(), sample.item).inputs,
        )
