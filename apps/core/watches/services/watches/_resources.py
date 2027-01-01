"""`ResourcesMixin`, mixed into `WatchActionService` (which provides
`account_id`): what a step save checks of the resource it points at (a
saved webhook, `webhook_id`; a saved OpenBower signal, `signal_id`; an LLM
connection, `connection_id`), each
scoped to the account: `resource_of` (no query), `missing_resources`
once for a whole chain before anything is written, `lock_resources`
inside a write's transaction (the check a write makes), and
`resource_names` for a read. For a guarded delete
(`watches.operations.resource_steps.ResourceDeleteOperation`), the module's
`resource_service` (its lock for the delete, then the delete) and
`resource_in_use_fix` (what a refused delete says to do first) read the same
table. What each kind needs (its service, the config field a refusal sits
under, what the step is told when it's gone, what to do before its delete)
is one spec in `_KIND_SPECS` (`_resource_kinds.py`). Where a step sends at send time is the action's
(`watches.actions`: `HttpDeliveryAction.target`), not this."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from functools import cached_property
from typing import TYPE_CHECKING, Any

from integrations.services import ConnectionNeeded, ConnectionService, LLMModelLists
from openmagpie_schema.connections import ConnectionKind
from openmagpie_schema.watch import WatchActionInput
from openmagpie_schema.watch_actions import ActionResource, EngineActionConfigBase, WatchActionConfigBase
from openmagpie_schema.watch_enums import ActionResourceKind
from watches.models.watch_action import WatchAction
from watches.policy import PolicyError

from ._resource_kinds import ResourceService, _llm_step_kinds, _spec, resource_service
from ._step_input_checks import StepInputError

# Where a refused model sits in an LLM step's config.
STEP_MODEL_FIELD = "engine.model"


class ResourcesMixin:
    account_id: str

    if TYPE_CHECKING:  # the chain service's own (SavePrepMixin), which it brings

        def prepared(self, actions: Sequence[WatchActionInput]) -> list[WatchActionInput]: ...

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
        if kind in _llm_step_kinds() and not self._has_llm:
            return str(ConnectionNeeded.no_llm())
        return None

    def preview_chain(self, path_id: str | None, actions: Sequence[WatchActionInput]) -> list[WatchActionInput]:
        """A whole-watch dry run's steps as a save would keep them: readied by
        their kinds (`prepared`, as `WatchService.create` / `update` do), then the
        model check (a write's is in `replace_chain_locked`, against the rows it
        reads under the lock), each step against its saved config on `path_id`'s
        chain, one query (None: a new watch's, every step new)."""
        actions = self.prepared(actions)
        saved: dict[str, Mapping[str, Any]] = {}
        if path_id is not None:
            rows = WatchAction.objects.filter(account_id=self.account_id, path_id=path_id).values_list("id", "config")
            saved = {str(row_id): config for row_id, config in rows}
        self.assert_chain_models([(spec.config, saved.get((spec.id or "").strip())) for spec in actions])
        return actions

    def assert_chain_models(self, chain: Sequence[tuple[object, Mapping[str, Any] | None]]) -> None:
        """`model_refusal` for a whole chain, each step's config (a plugin
        kind's untyped one has no model) against its saved one (None: a new
        step), refused under the step (`StepInputError` at `engine.model`)."""
        for index, (config, prior) in enumerate(chain):
            if isinstance(config, WatchActionConfigBase) and (refusal := self.model_refusal(config, prior)):
                raise StepInputError(str(refusal), index=index, path=STEP_MODEL_FIELD)

    @cached_property
    def _llm_model_lists(self) -> LLMModelLists:
        """What the account's LLM connections last listed, one read for every step a save checks."""
        return ConnectionService(account_id=self.account_id).reports.llm_model_lists()

    def model_refusal(self, config: WatchActionConfigBase, prior: Mapping[str, Any] | None) -> PolicyError | None:
        """Why an LLM step's `engine.model` can't be saved: it names no
        connection, or its connection listed models at its last check and
        this isn't one. The one exception to a report deciding nothing:
        it refuses only a new choice (a new step, or a changed connection or
        model; `prior` is the step's saved config) and only when its list
        can say (`LLMReport.says_serves`), so a step nobody changed always
        saves. None otherwise."""
        if not isinstance(config, EngineActionConfigBase) or not config.engine.model:
            return None
        if prior is not None and _choice_of(prior) == (config.connection_id, config.engine.model):
            return None
        model = config.engine.model
        # A model belongs to an LLM: without one it would move with the default.
        if config.connection_id is None:
            return PolicyError(
                "Pick the connection this model runs on, or leave the model empty for the default's",
                STEP_MODEL_FIELD,
            )
        if (refused := self._llm_model_lists.not_served(config.connection_id, model)) is None:
            return None
        words = (
            f"{refused.connection_name} doesn't serve {model}: pick a model it serves, leave it empty for its "
            "default, or check the connection again if it serves it now"
        )
        if refused.served_by is not None:
            words += f" ({refused.served_by} serves it)"
        return PolicyError(words, STEP_MODEL_FIELD)

    def assert_model_served(self, config: WatchActionConfigBase, prior: Mapping[str, Any] | None) -> None:
        """Refuse an LLM step's new model its connection doesn't serve (`model_refusal`)."""
        if refusal := self.model_refusal(config, prior):
            raise refusal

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

    def lock_step_resources(self, rows: Sequence[WatchAction], *, chain: bool = False) -> None:
        """`lock_resources` for steps being written, plus the account's
        default LLM connection when one of them runs on it naming none, so
        the last one's delete either went first (this refuses, as
        `llm_refusal` would) or waits and sees the step. Refused under the
        step for a chain (`StepInputError`: `actions.N.config.webhook_id` /
        `signal_id` / `connection_id`), else the step's own refusal."""
        default = self._default_llm(rows)
        try:
            self.lock_resources([*(row.resource for row in rows), default])
        except ResourceGoneError as exc:
            if exc.resource != default:
                if not chain:
                    raise
                index = next(i for i, row in enumerate(rows) if row.resource == exc.resource)
                raise StepInputError(str(exc), index=index, path=exc.field or "") from exc
            words = str(ConnectionNeeded.no_llm())
            if not chain:
                raise PolicyError(words) from exc
            index = next(i for i, row in enumerate(rows) if _on_default_llm(row))
            raise StepInputError(words, index=index, path="") from exc

    def lock_chain_resources(self, chain: Sequence[WatchAction]) -> None:
        """`lock_step_resources` for a whole chain's write."""
        self.assert_llm(chain, chain=True)
        self.lock_step_resources(chain, chain=True)

    def _default_llm(self, rows: Sequence[WatchAction]) -> ActionResource | None:
        """The account's default LLM connection as a resource to lock, when
        one of `rows` runs on it naming none; None otherwise or with none
        (`llm_refusal` refused that). A default moved meanwhile leaves
        another default, which its own rule keeps from being deleted."""
        if not any(_on_default_llm(row) for row in rows):
            return None
        default = ConnectionService(account_id=self.account_id).default_of(ConnectionKind.LLM)
        return None if default is None else ActionResource(ActionResourceKind.LLM_CONNECTION, str(default.id))


def _on_default_llm(row: WatchAction) -> bool:
    """Whether `row` is an LLM step that names no connection."""
    return row.resource is None and str(row.kind) in _llm_step_kinds()


def _choice_of(saved: Mapping[str, Any]) -> tuple[object, object]:
    """A saved LLM step's connection and model, as its config holds them."""
    engine = saved.get("engine")
    return saved.get("connection_id"), engine.get("model", "") if isinstance(engine, dict) else ""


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
    `signal_id`, `connection_id`). `resource` names it."""

    def __init__(self, resource: ActionResource) -> None:
        spec = _spec(resource.kind)
        super().__init__(spec.gone_message.format(id=resource.id), spec.config_field)
        self.resource = resource
