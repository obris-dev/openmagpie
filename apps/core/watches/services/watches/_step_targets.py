"""`StepTargetsMixin`, mixed into `WatchActionService` (which provides
`account_id`): where a webhook step sends, the one resolver every send reads
its target through (`step_target`), and what a step save checks of the saved
resource it points at: `resource_of` (no query), `missing_resources` once for
a whole chain before anything is written, and `lock_resources` inside a
write's transaction, the check a write makes. A step holds its own target (`WebhookConfig.own_target`) or
points at a saved webhook (`webhook_id`), read through `WebhookService`,
scoped to the account and checked in full, as a send needs."""

from __future__ import annotations

import logging
from collections.abc import Iterable, Sequence
from functools import cached_property
from typing import Any

from pydantic import ValidationError

from common.fields import is_valid_ulid
from openmagpie_schema.watch_actions import SavedResource, WatchActionConfigBase, WebhookConfig, WebhookTarget
from openmagpie_schema.watch_enums import SavedResourceKind, WatchActionKind
from vault.box import SecretsUnreadable
from watches import run_messages
from watches.models.watch_action import WatchAction
from watches.policy import PolicyError
from watches.registry import load_config, merge_config
from webhooks.services import WebhookService

from ._step_input_checks import StepInputError

logger = logging.getLogger("watches")


class TargetUnavailableError(Exception):
    """The step's saved webhook can't be sent to; the message is the run's."""


class StepTargetsMixin:
    account_id: str

    @cached_property
    def webhook_svc(self) -> WebhookService:
        return WebhookService(account_id=self.account_id)

    def step_target(self, config: WebhookConfig) -> WebhookTarget:
        """The target a send of a step with `config` goes to. Raises
        `TargetUnavailableError` when its saved webhook is gone, its stored
        target can't be read with this server's key, or no longer passes
        today's checks."""
        own = config.own_target()
        if own is not None:
            return own
        assert config.webhook_id is not None  # one or the other (`WebhookConfig._one_target`)
        webhook = self.webhook_svc.find_by_id(config.webhook_id)
        if webhook is None:
            raise TargetUnavailableError(run_messages.WEBHOOK_SAVED_GONE)
        try:
            return self.webhook_svc.sendable_target(webhook)
        except SecretsUnreadable as exc:
            logger.warning("webhook %s: its saved target can't be read with this server's key", webhook.id)
            raise TargetUnavailableError(run_messages.WEBHOOK_SAVED_UNREADABLE) from exc
        except ValidationError as exc:
            # Where it fails, never what's there: the target's values are secrets.
            failing = ", ".join(".".join(str(part) for part in error["loc"]) for error in exc.errors())
            logger.warning("webhook %s: its saved target doesn't pass today's checks (%s)", webhook.id, failing)
            raise TargetUnavailableError(run_messages.WEBHOOK_SAVED_INVALID) from exc

    def resource_of(self, config: WatchActionConfigBase) -> SavedResource | None:
        """The saved resource a step's `config` points at (`saved_resource()`),
        None when it points at none. No query: whether it's the account's is
        `missing_resources` (a check before any write, or a dry run's) and,
        on a write, `lock_resources`. Raises on a kind of saved resource this
        has no check or lock for."""
        resource = config.saved_resource()
        if resource is not None:
            _check_kind(resource)
        return resource

    def test_config(self, path_id: str, config: dict[str, Any], *, step_id: str | None) -> WebhookConfig:
        """The config a webhook step's Send a test sends with: `config` checked
        as a save would (shape, policy), its masked secrets restored from step
        `step_id` when given (one of this path's webhook steps, else
        `NoSuchWebhookStepError`), refused for a step not added yet."""
        prior = None
        if step_id:
            step = (
                WatchAction.objects.filter(
                    account_id=self.account_id, path_id=path_id, kind=WatchActionKind.WEBHOOK.value, id=step_id
                ).first()
                if is_valid_ulid(step_id)
                else None
            )
            if step is None:
                raise NoSuchWebhookStepError(step_id)
            try:
                prior = load_config(step)
            except ValidationError:
                prior = None  # unreadable as saved: nothing to keep a masked secret from
        checked = merge_config(WatchActionKind.WEBHOOK.value, config, prior)
        assert isinstance(checked, WebhookConfig)  # the registry's type for the kind
        return checked

    def apply_config(self, row: WatchAction, config: WatchActionConfigBase) -> SavedResource | None:
        """Set a step's config and the saved resource it points at, from one
        typed config, so the two can't drift: every step write (and the
        whole-watch preview's row) sets them here and nowhere else. Returns
        what it points at, for the check or the lock."""
        row.config = config.model_dump(mode="json")
        row.saved_resource = self.resource_of(config)
        return row.saved_resource

    def missing_resources(self, resources: Iterable[SavedResource | None]) -> set[str]:
        """Of the saved resources these steps point at, the ids that aren't the
        account's. One query, whatever the number of steps (at most
        `PATH_MAX_ACTIONS`)."""
        ids = _webhook_ids(resources)
        return set(ids) - self.webhook_svc.existing_ids(ids) if ids else set()

    def assert_resources(self, resources: Iterable[SavedResource | None]) -> None:
        """Refuse when one of these isn't the account's (`SavedResourceGoneError`),
        as a write's lock would: a dry run's check, which takes no lock."""
        if missing := sorted(self.missing_resources(resources)):
            raise SavedResourceGoneError(missing[0])

    def lock_resources(self, resources: Iterable[SavedResource | None]) -> None:
        """Inside a step write's transaction: lock the saved resources its
        steps point at (`FOR NO KEY UPDATE`, which waits on a delete's `FOR
        UPDATE`), or refuse when one is gone (`SavedResourceGoneError`): the check
        a write makes. A delete then either went first (this refuses) or waits
        and sees the step (it refuses, `WebhookDeleteOperation`)."""
        webhook_ids = _webhook_ids(resources)
        found = self.webhook_svc.lock_existing(webhook_ids)
        if gone := sorted(set(webhook_ids) - found):
            raise SavedResourceGoneError(gone[0])

    def lock_chain_resources(self, chain: Sequence[WatchAction]) -> None:
        """`lock_resources` for a whole chain's write, a refusal under the
        step that points at it (`StepInputError`: `actions.N.config.webhook_id`)."""
        try:
            self.lock_resources([row.saved_resource for row in chain])
        except SavedResourceGoneError as exc:
            index = next(i for i, row in enumerate(chain) if row.resource_id == exc.resource_id)
            raise StepInputError(str(exc), index=index, path=exc.field or "") from exc


def _check_kind(resource: SavedResource) -> None:
    """A saved webhook is the only kind of saved resource with a check and a
    lock today: another kind raises here, pointing at the place that needs
    them."""
    if resource.kind is not SavedResourceKind.WEBHOOK:
        raise ValueError(f"no check for saved resource kind {resource.kind!r}: add one here")


def _webhook_ids(resources: Iterable[SavedResource | None]) -> list[str]:
    """The saved webhooks these steps point at (`_check_kind` on each)."""
    ids = []
    for resource in resources:
        if resource is None:
            continue
        _check_kind(resource)
        ids.append(resource.id)
    return ids


class NoSuchWebhookStepError(Exception):
    """A step's test named an `id` that isn't one of the watch's webhook steps."""

    def __init__(self, step_id: str) -> None:
        super().__init__(f"this watch has no webhook step {step_id}: leave `id` out for a step not added yet")


class SavedResourceGoneError(PolicyError):
    """A step points at a saved webhook that isn't the account's (never was,
    or deleted): refused under `webhook_id`. `resource_id` names it."""

    def __init__(self, resource_id: str) -> None:
        super().__init__(f"there's no saved webhook {resource_id}: pick one from Settings | Webhooks", "webhook_id")
        self.resource_id = resource_id
