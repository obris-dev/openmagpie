"""`ResourcesMixin`, mixed into `WatchActionService` (which provides
`account_id`): what a step save checks of the resource it points at (a
saved webhook, `webhook_id`; a saved OpenBower signal, `signal_id`), each
scoped to the account: `resource_of` (no query), `missing_resources`
once for a whole chain before anything is written, `lock_resources`
inside a write's transaction (the check a write makes), and
`resource_names` for a read. For a guarded delete
(`watches.operations.resource_steps.ResourceDeleteOperation`), the module's
`resource_service` (its lock for the delete, then the delete) and
`resource_noun` (what it's called) read the same table. What each kind needs (its service, the
config field a refusal sits under, what the step is told when it's gone,
its noun) is one spec in `_KIND_SPECS`. Where a step sends at send time is the action's
(`watches.actions`: `HttpDeliveryAction.target`), not this."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from functools import cached_property
from typing import Any, Protocol

from integrations.models import OpenBowerSignal
from integrations.openbower.services.signals import OpenBowerSignalService
from integrations.services import ConnectionNeeded, ConnectionService
from openmagpie_schema.watch_actions import ActionResource, EngineActionConfigBase, WatchActionConfigBase
from openmagpie_schema.watch_enums import ActionResourceKind
from watches.models.watch_action import WatchAction
from watches.policy import PolicyError
from watches.registry import get_config_class
from webhooks.models import Webhook
from webhooks.services import WebhookService

from ._step_input_checks import StepInputError


class ResourceService[Row](Protocol):
    """What the checks, locks, names and a delete ask of one kind's
    service (`WebhookService`, `OpenBowerSignalService`); `Row` is its model,
    so the delete takes the row its lock gave."""

    def existing_ids(self, ids: Iterable[str], /) -> set[str]: ...
    def lock_existing(self, ids: Iterable[str], /) -> set[str]: ...
    def names(self, ids: Iterable[str], /) -> dict[str, str]: ...
    def lock_for_delete(self, row_id: str, /) -> Row | None: ...
    def delete(self, row: Row, /) -> None: ...


class ResourcesMixin:
    account_id: str

    @cached_property
    def _resource_svcs(self) -> dict[ActionResourceKind, ResourceService[Any]]:
        return {}

    def _resource_svc(self, kind: ActionResourceKind) -> ResourceService[Any]:
        """`kind`'s service for this account, made once (its spec's)."""
        services = self._resource_svcs
        if kind not in services:
            services[kind] = resource_service(kind, self.account_id)
        return services[kind]

    def resource_of(self, config: WatchActionConfigBase) -> ActionResource | None:
        """The resource a step's `config` points at (`resource()`),
        None when it points at none. No query: whether it's the account's is
        `missing_resources` (a check before any write, or a dry run's) and,
        on a write, `lock_resources`. Raises on a kind of resource with
        no spec in `_KIND_SPECS`."""
        resource = config.resource()
        if resource is not None:
            _spec(resource.kind)
        return resource

    def apply_config(self, row: WatchAction, config: WatchActionConfigBase) -> ActionResource | None:
        """Set a step's config and the resource it points at, from one
        typed config, so the two can't drift: every step write (and the
        whole-watch preview's row) sets them here and nowhere else. Returns
        what it points at, for the check or the lock."""
        row.config = config.model_dump(mode="json")
        row.resource = self.resource_of(config)
        return row.resource

    def missing_resources(self, resources: Iterable[ActionResource | None]) -> set[ActionResource]:
        """Of the resources these steps point at, the ones that aren't the
        account's, each with its kind (an id is only unique within its kind:
        a webhook's id pasted as a `signal_id` is a missing signal, not a
        missing webhook). One query per kind, whatever the number of steps
        (at most `PATH_MAX_ACTIONS`)."""
        missing: set[ActionResource] = set()
        for kind, ids in _by_kind(resources).items():
            found = self._resource_svc(kind).existing_ids(ids)
            missing |= {ActionResource(kind, gone) for gone in set(ids) - found}
        return missing

    def resource_names(self, resources: Iterable[ActionResource | None]) -> dict[ActionResource, str]:
        """Each of these resources' name, one query per kind (one another
        account's, or gone, has no key). Unpaged: callers pass a chain's
        pointers, at most `PATH_MAX_ACTIONS`."""
        names: dict[ActionResource, str] = {}
        for kind, ids in _by_kind(resources).items():
            names |= {ActionResource(kind, id_): name for id_, name in self._resource_svc(kind).names(ids).items()}
        return names

    @cached_property
    def _has_llm(self) -> bool:
        return ConnectionService(account_id=self.account_id).has_llm()

    def llm_refusal(self, kind: str) -> str | None:
        """Why a step of `kind` can't be saved: an LLM step (filter, extract)
        on an account with no LLM connection, whose every run would error.
        None otherwise. A connection that can't be used is left to the run,
        which says why."""
        if issubclass(get_config_class(kind), EngineActionConfigBase) and not self._has_llm:
            return str(ConnectionNeeded.no_llm())
        return None

    def assert_llm(self, rows: Sequence[WatchAction], *, chain: bool = False) -> None:
        """`llm_refusal` for steps being written: under the step for a chain
        (`StepInputError`), else the step's own `PolicyError`."""
        for index, row in enumerate(rows):
            if words := self.llm_refusal(str(row.kind)):
                raise StepInputError(words, index=index, path="") if chain else PolicyError(words)

    def assert_resources(self, resources: Iterable[ActionResource | None]) -> None:
        """Refuse when one of these isn't the account's (`ResourceGoneError`),
        as a write's lock would: a dry run's check, which takes no lock."""
        if missing := sorted(self.missing_resources(resources)):
            raise ResourceGoneError(missing[0])

    def lock_resources(self, resources: Iterable[ActionResource | None]) -> None:
        """Inside a step write's transaction: lock the resources its
        steps point at (`FOR NO KEY UPDATE`, which waits on a delete's `FOR
        UPDATE`), kind by kind in a fixed order so two writers can't
        deadlock, or refuse when one is gone (`ResourceGoneError`): the
        check a write makes. A resource's delete then either went first (this
        refuses) or waits and sees the step (it refuses,
        `ResourceDeleteOperation`)."""
        for kind, ids in sorted(_by_kind(resources).items()):
            found = self._resource_svc(kind).lock_existing(ids)
            if gone := sorted(set(ids) - found):
                raise ResourceGoneError(ActionResource(kind, gone[0]))

    def lock_chain_resources(self, chain: Sequence[WatchAction]) -> None:
        """`lock_resources` for a whole chain's write, a refusal under the
        step that points at it (`StepInputError`: `actions.N.config.webhook_id` /
        `signal_id`)."""
        self.assert_llm(chain, chain=True)
        try:
            self.lock_resources([row.resource for row in chain])
        except ResourceGoneError as exc:
            index = next(i for i, row in enumerate(chain) if row.resource == exc.resource)
            raise StepInputError(str(exc), index=index, path=exc.field or "") from exc


@dataclass(frozen=True)
class _KindSpec[Row]:
    """One kind of resource, as a step's save needs it: the service that
    looks it up (which ids are the account's, a lock while the step is
    written, their names, a lock and the delete for one), the config field
    that names it (where a refusal sits), what the step is told when it's
    gone, and what a person calls it."""

    service: Callable[[str], ResourceService[Row]]
    config_field: str
    gone_message: str
    noun: str


# Every kind of resource, one spec each (a kind with none raises in `_spec`;
# `tests_bower_pointer` holds the table to `ActionResourceKind`). Any: the
# table holds every kind; each entry names its own row, which its service is
# checked against.
_KIND_SPECS: dict[ActionResourceKind, _KindSpec[Any]] = {
    ActionResourceKind.WEBHOOK: _KindSpec[Webhook](
        service=lambda account_id: WebhookService(account_id=account_id),
        config_field="webhook_id",
        gone_message="there's no saved webhook {id}: pick one from Settings | Webhooks",
        noun="webhook",
    ),
    ActionResourceKind.OPENBOWER_SIGNAL: _KindSpec[OpenBowerSignal](
        service=lambda account_id: OpenBowerSignalService(account_id=account_id),
        config_field="signal_id",
        gone_message="there's no saved OpenBower signal {id}: pick one from Settings | OpenBower",
        noun="signal",
    ),
}


def _spec(kind: ActionResourceKind) -> _KindSpec[Any]:
    """`kind`'s spec in `_KIND_SPECS`; raises for a kind with none, pointing
    at the place that needs it."""
    try:
        return _KIND_SPECS[kind]
    except KeyError:
        raise ValueError(f"no spec for resource kind {kind!r}: add one to _KIND_SPECS") from None


def resource_service(kind: ActionResourceKind, account_id: str) -> ResourceService[Any]:
    """`kind`'s service for `account_id` (its spec's), for what's done to one
    resource by id: a guarded delete (`watches.operations.resource_steps`)."""
    return _spec(kind).service(account_id)


def resource_noun(kind: ActionResourceKind) -> str:
    """What a person calls `kind` ("webhook", "signal"), for words that name it."""
    return _spec(kind).noun


def _by_kind(resources: Iterable[ActionResource | None]) -> dict[ActionResourceKind, list[str]]:
    """The resources these steps point at, their ids by kind (each kind
    checked to have a spec)."""
    grouped: dict[ActionResourceKind, list[str]] = {}
    for resource in resources:
        if resource is None:
            continue
        _spec(resource.kind)
        grouped.setdefault(resource.kind, []).append(resource.id)
    return grouped


class ResourceGoneError(PolicyError):
    """A step points at a resource that isn't the account's (never was,
    or deleted): refused under the config field that names it (`webhook_id`,
    `signal_id`). `resource` names it."""

    def __init__(self, resource: ActionResource) -> None:
        spec = _spec(resource.kind)
        super().__init__(spec.gone_message.format(id=resource.id), spec.config_field)
        self.resource = resource
