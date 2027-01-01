"""What `watches` knows of each kind of resource a step points at, one
spec each in `_KIND_SPECS` (its service, the config field a refusal sits
under, what the step is told when it's gone, what a refused delete says to
do first, and the steps that use it as the account's default), and the
`ResourceService` protocol each kind's service meets. Read by a step save
(`_resources.ResourcesMixin`) and a guarded delete
(`watches.operations.resource_steps`)."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any, Protocol

from integrations.models import Connection, OpenBowerSignal
from integrations.openbower.services.signals import OpenBowerSignalService
from integrations.services import ConnectionResources
from openmagpie_schema.connection_kinds import keeps_a_default, step_resource_kind
from openmagpie_schema.connections import ConnectionKind
from openmagpie_schema.watch_actions import ActionResource, EngineActionConfigBase
from openmagpie_schema.watch_enums import ActionResourceKind
from watches.registry import get_config_class, known_kinds
from webhooks.models import Webhook
from webhooks.services import WebhookService


class ResourceService[Row](Protocol):
    """What the checks, locks, names and a delete ask of one kind's
    service (`WebhookService`, `OpenBowerSignalService`, `ConnectionResources`); `Row` is its model,
    so the delete takes the row its lock gave."""

    def find_by_id(self, row_id: str) -> Row | None: ...
    def existing_ids(self, ids: Iterable[str], /) -> set[str]: ...
    def lock_existing(self, ids: Iterable[str], /) -> set[str]: ...
    def names(self, ids: Iterable[str], /) -> dict[str, str]: ...
    def lock_for_delete(self, row_id: str, /) -> Row | None: ...
    def delete(self, row: Row, /) -> None: ...


@dataclass(frozen=True)
class _KindSpec[Row]:
    """One kind of resource, as a step's save needs it: the service that
    looks it up (which ids are the account's, a lock while the step is
    written, their names, a lock and the delete for one), the config field
    that names it (where a refusal sits), what the step is told when it's
    gone, what a refused delete says to do first (`in_use_fix`), and, for a
    kind a step can use as the account's default without naming it: the step
    kinds that do when a row is the default (`default_step_kinds`), whether a
    row is the account's last (`is_last`: only the last one's delete waits on
    them, the default rule refuses the rest) and what its refused delete
    says (`last_in_use_fix`). None for a kind every step names."""

    service: Callable[[str], ResourceService[Row]]
    config_field: str
    gone_message: str
    in_use_fix: str
    default_step_kinds: Callable[[Row], frozenset[str]] | None = None
    is_last: Callable[[str, Row], bool] | None = None
    last_in_use_fix: str | None = None


def _connection_spec(
    kind: ConnectionKind,
    *,
    gone_message: str,
    in_use_fix: str,
    default_step_kinds: Callable[[Connection], frozenset[str]] | None = None,
    last_in_use_fix: str | None = None,
) -> tuple[ActionResourceKind, _KindSpec[Connection]]:
    """A connection kind's spec, under the resource kind its entry in
    `CONNECTION_KINDS` names (`step_resource`): what every one shares (its
    service, over the kind, and the config field a step names it by) with
    its own words and, for a kind with a default, its default rules (the
    last one's delete is held by its service's `is_last`). Raises for a kind
    no step uses, or a default kind's spec without its words."""
    resource = step_resource_kind(kind)
    if resource is None:
        raise ValueError(f"no step uses {kind} connections: set step_resource in CONNECTION_KINDS first")
    has_default = keeps_a_default(kind)
    if has_default != (default_step_kinds is not None and last_in_use_fix is not None):
        raise ValueError(
            f"a {kind} spec gives default_step_kinds and last_in_use_fix when, and only when, it keeps a default"
        )

    def service(account_id: str) -> ConnectionResources:
        return ConnectionResources(account_id=account_id, kind=kind)

    return resource, _KindSpec[Connection](
        service=service,
        config_field="connection_id",
        gone_message=gone_message,
        in_use_fix=in_use_fix,
        default_step_kinds=default_step_kinds,
        is_last=(lambda account_id, connection: service(account_id).is_last(connection)) if has_default else None,
        last_in_use_fix=last_in_use_fix,
    )


# Every kind of resource, one spec each (a kind with none raises in `_spec`;
# `tests_bower_pointer` holds the table to `ActionResourceKind`). Any: the
# table holds every kind; each entry names its own row, which its service is
# checked against.
_KIND_SPECS: dict[ActionResourceKind, _KindSpec[Any]] = {
    ActionResourceKind.WEBHOOK: _KindSpec[Webhook](
        service=lambda account_id: WebhookService(account_id=account_id),
        config_field="webhook_id",
        gone_message="there's no saved webhook {id}: pick one from Settings | Webhooks",
        in_use_fix="Point the steps that send to it at another webhook or a URL of their own first.",
    ),
    ActionResourceKind.OPENBOWER_SIGNAL: _KindSpec[OpenBowerSignal](
        service=lambda account_id: OpenBowerSignalService(account_id=account_id),
        config_field="signal_id",
        gone_message="there's no saved OpenBower signal {id}: pick one from Settings | OpenBower",
        in_use_fix="Point the steps that send to it at another signal or a URL of their own first.",
    ),
}
# A connection kind's spec sits under the resource kind its entry names.
_KIND_SPECS.update(
    [
        _connection_spec(
            ConnectionKind.LLM,
            gone_message="there's no LLM connection {id} in this account: pick another, or run the step on the default",
            in_use_fix="Point the steps that run on it at another connection, or the default, first.",
            default_step_kinds=lambda connection: _llm_step_kinds() if connection.is_default else frozenset(),
            # Steps that name it count too: making another the default doesn't free those.
            last_in_use_fix=(
                "Add another LLM connection, make it the default and point the steps that name this one at it, "
                "or remove those steps, first."
            ),
        ),
        _connection_spec(
            ConnectionKind.SLACK,
            gone_message="there's no Slack connection {id} in this account: pick another",
            in_use_fix="Point the steps that post through it at another Slack connection, or remove them, first.",
        ),
    ]
)


def _llm_step_kinds() -> frozenset[str]:
    """The step kinds that run on an LLM (read live: a plugin registers its kind at startup)."""
    return frozenset(kind for kind in known_kinds() if issubclass(get_config_class(kind), EngineActionConfigBase))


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


def resource_default_step_kinds(resource: ActionResource, account_id: str, row: Any = None) -> frozenset[str]:
    """The step kinds that run on `resource` as the account's default,
    naming nothing (a step on the default LLM runs on the default
    connection), from its row (`row` when the caller holds it, else read);
    none when it isn't the default, for a kind every step names, or a row
    that's gone."""
    spec = _spec(resource.kind)
    if spec.default_step_kinds is None:
        return frozenset()
    if row is None:
        row = spec.service(account_id).find_by_id(resource.id)
    return frozenset() if row is None else spec.default_step_kinds(row)


def resource_last_blockers(resource: ActionResource, account_id: str, row: Any) -> tuple[frozenset[str], str] | None:
    """For the account's last row of its kind: the step kinds on the default
    that hold its delete, and what its refusal says to do first. None for
    any other row (the default with others left is refused by its own
    rule: making another the default moves its steps) or a kind every step
    names."""
    spec = _spec(resource.kind)
    kinds = resource_default_step_kinds(resource, account_id, row)
    if not kinds or spec.is_last is None or spec.last_in_use_fix is None or not spec.is_last(account_id, row):
        return None
    return kinds, spec.last_in_use_fix


def resource_in_use_fix(kind: ActionResourceKind) -> str:
    """What a refused delete of a `kind` says to do first."""
    return _spec(kind).in_use_fix
