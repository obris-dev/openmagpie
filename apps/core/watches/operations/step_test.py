"""Send a test from a webhook step (a watch's step drawer; Settings' test of a
saved webhook is `webhook_test`): what that step would send, now, to where
it sends (its own URL or its saved webhook: `webhook_target`, as a send reads it). The watch's real
id and name, the step's id (a new one for a step not added yet), its
delivery (a digest carries its window, ending now), and its newest item with
its `fields` map applied: an item field as it is, another step's output as
None (nothing ran). A watch with no items yet sends a sample one
(`sample_payload`'s). Its key is the real `<kind>:<id>` form but new on each
send, never the item's own: a receiver that drops repeats would otherwise
drop the item's real delivery later. Sent and reported as Settings' test is (`send_to`);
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
from openmagpie_schema.watch_actions import WebhookConfig
from openmagpie_schema.watch_enums import WatchActionKind
from openmagpie_schema.webhooks import WebhookTestResponse
from watches.actions._delivery_action import TargetUnavailableError
from watches.actions.protocol import ActionContext, ActionItem
from watches.actions.webhook import build_payload, webhook_target
from watches.delivery_key import delivery_key_of
from watches.models import Watch, WatchAction
from watches.registry import load_config, merge_config
from watches.services import WatchActionService, WatchService
from watches.services.step_inputs import StepInputsService

from .webhook_test import sample_payload, send_to


class NoSuchWebhookStepError(Exception):
    """A step's test named an `id` that isn't one of the watch's webhook steps."""

    def __init__(self, step_id: str) -> None:
        super().__init__(f"this watch has no webhook step {step_id}: leave `id` out for a step not added yet")


def step_test_config(watch: Watch, config: dict[str, Any], *, step_id: str | None) -> WebhookConfig:
    """The config a webhook step's Send a test sends with: `config` checked
    as a save would (shape, policy), its masked secrets restored from step
    `step_id` when given (one of `watch`'s webhook steps, else
    `NoSuchWebhookStepError`), refused for a step not added yet."""
    prior = None
    if step_id:
        try:
            step = WatchActionService(account_id=str(watch.account_id)).get(step_id) if is_valid_ulid(step_id) else None
        except WatchAction.DoesNotExist:
            step = None
        if step is None or step.path_id != watch.initial_path_id or step.kind != WatchActionKind.WEBHOOK.value:
            raise NoSuchWebhookStepError(step_id)
        try:
            prior = load_config(step)
        except ValidationError:
            prior = None  # unreadable as saved: nothing to keep a masked secret from
    checked = merge_config(WatchActionKind.WEBHOOK.value, config, prior)
    assert isinstance(checked, WebhookConfig)  # the registry's type for the kind
    return checked


class StepTestOperation:
    """`StepTestOperation(watch, config, action_id=...).run()`: send what a step
    with `config` on `watch` would send, and say what came back. `config` is
    checked and its masked secrets restored already; `action_id` is the
    step's, or None for one not added yet."""

    def __init__(self, watch: Watch, config: WebhookConfig, *, action_id: str | None = None) -> None:
        self.watch = watch
        self.config = config
        self.action_id = action_id
        self.account_id = str(watch.account_id)

    @cached_property
    def item_svc(self) -> FeedItemService:
        return FeedItemService(account_id=self.account_id)

    @cached_property
    def watch_svc(self) -> WatchService:
        return WatchService(account_id=self.account_id)

    def run(self) -> WebhookTestResponse:
        try:
            target = webhook_target(self.config, account_id=self.account_id)
        except TargetUnavailableError as exc:
            return WebhookTestResponse(ok=False, error=str(exc))
        step = WatchAction(id=self.action_id or ulid.ulid(), account_id=self.account_id, kind=WebhookConfig.CONFIG_KIND)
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
        body = build_payload(step, [item], context).model_dump(mode="json")
        return send_to(target, body, item_count=1)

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
