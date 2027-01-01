"""Action-implementation registry: kind -> runnable `Action` instance.

The EXECUTION-layer registry, distinct from `watches.registry` (the
CONFIG-layer kind -> Pydantic config class). The drain looks up the impl
for a run's `action.kind` here and calls `.run(...)`. A new action kind
registers its impl here ; same shape as `engine.registry` /
`sources.registry`.
"""

from typing import Any

from pydantic import BaseModel

from common.models import reject_bad_plugin_kind
from openmagpie_schema.watch_actions import WatchActionConfigBase
from watches.delivered_item import check_delivered_item_hooks

from ._delivery_action import HttpDeliveryAction, check_body_signature
from .bower import BowerAction
from .extract import ExtractAction
from .log import LogAction
from .protocol import BATCH_LIMITS, ROLE, Action, ActionRole, DeliveryAction, batch_limit, role_of
from .semantic_filter import SemanticFilterAction
from .slack import SlackAction
from .webhook import WebhookAction

_REGISTRY: dict[str, Action] = {
    SemanticFilterAction.kind: SemanticFilterAction(),
    ExtractAction.kind: ExtractAction(),
    WebhookAction.kind: WebhookAction(),
    BowerAction.kind: BowerAction(),
    SlackAction.kind: SlackAction(),
    LogAction.kind: LogAction(),
}

# Core kinds captured before any plugin registers; a plugin can't replace one.
_BUILTIN_KINDS = frozenset(_REGISTRY)


def get(kind: str) -> Action:
    """The runnable Action for `kind`. Raises KeyError if no impl is
    registered (a kind that validates as config but has no executor yet ;
    the drain treats that as a permanent ERROR on the run)."""
    return _REGISTRY[kind]


def delivery_action_for(kind: str) -> HttpDeliveryAction[Any] | None:
    """The action a step of `kind` sends through: the one answer to which
    steps send to a receiver (a step's Send test). Activity asks a wider
    question, which kinds deliver (`delivery_kinds`: these and the log).
    None for a kind that sends nowhere, or one this server doesn't have."""
    try:
        action = get(kind)
    except KeyError:
        return None
    return action if isinstance(action, HttpDeliveryAction) else None


def delivery_kinds() -> frozenset[str]:
    """The kinds whose success delivers an item (`ActionRole.DELIVERY`: the
    receivers and the log), plugins' included: read live, since a plugin
    registers at startup."""
    return _kinds_of(ActionRole.DELIVERY)


def filter_kinds() -> frozenset[str]:
    """The kinds that decide whether an item goes on (`ActionRole.FILTER`),
    plugins' included: read live."""
    return _kinds_of(ActionRole.FILTER)


def _kinds_of(role: ActionRole) -> frozenset[str]:
    return frozenset(kind for kind, action in _REGISTRY.items() if role_of(action) is role)


def action_kinds() -> frozenset[str]:
    """Every kind with a runnable action, plugins' included: read live."""
    return frozenset(_REGISTRY)


def register(action: Action) -> None:
    """Register a plugin action impl by its `kind`. Raises if `kind` is empty (mirrors
    the config registry) or a built-in (a plugin can't silently replace a core
    executor; pick a distinct kind), or if its role, a batch limit, a
    `delivered_item` it has or an HTTP delivery's `body` is the wrong shape."""
    reject_bad_plugin_kind(
        action.kind, builtin_kinds=_BUILTIN_KINDS, noun="action", owner=f"{type(action).__name__}.kind"
    )
    _check_role(action)
    for name in BATCH_LIMITS:
        limit = batch_limit(action, name)
        # A zero limit would gather an empty slice and close a window with runs still pending.
        if limit is not None and (isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0):
            raise ValueError(f"{type(action).__name__}.{name} must be a positive int or None, got {limit!r}")
    check_delivered_item_hooks(action)
    check_body_signature(action)
    existing = _REGISTRY.get(action.kind)
    if existing is not None and type(existing) is not type(action):
        # Fail loud on a collision (two plugins claiming the same kind); re-registering
        # the same impl class is idempotent. Silent last-wins would route runs to
        # whichever hook loaded last.
        raise ValueError(f"action kind {action.kind!r} already has an executor ({type(existing).__name__})")
    _REGISTRY[action.kind] = action


def _check_role(action: Action) -> None:
    """A role, when set, is an `ActionRole`, and a kind built on a delivery
    base (`DeliveryAction`, which `HttpDeliveryAction` extends) delivers."""
    name = type(action).__name__
    role = role_of(action)
    if role is not None and not isinstance(role, ActionRole):
        raise ValueError(f"{name}.{ROLE} must be an ActionRole or unset, got {role!r}")
    if isinstance(action, DeliveryAction) and role is not ActionRole.DELIVERY:
        raise ValueError(f"{name} is a delivery kind, so its {ROLE} must be {ActionRole.DELIVERY!r}, got {role!r}")


def register_action(
    action: Action,
    config: type[WatchActionConfigBase],
    result: type[BaseModel] | None = None,
) -> None:
    """Register a plugin action KIND end to end in one call: its runnable impl AND
    its typed config class (and optionally a result schema). The execution registry
    (here) and the config registry (`watches.registry`) are an internal split; a
    plugin author shouldn't juggle both, so this registers them and rejects an
    impl/config that disagree on the kind.

    Pass `result` to make the kind's run result ENFORCED: both terminal paths (the
    instant drain and the digest flush) validate a SUCCEEDED run's result against it
    and mark the run ERRORED on a mismatch, so a consumer can rely on the result shape
    the way it relies on the config. Omit it to keep the result an unchecked blob (the
    action's own responsibility, as with the built-in kinds). Use this from a plugin
    register hook."""
    from watches import registry as config_registry  # lazy: config layer has Django-model imports

    if action.kind != config.CONFIG_KIND:
        raise ValueError(
            f"action kind mismatch: impl kind={action.kind!r} but config CONFIG_KIND={config.CONFIG_KIND!r}"
        )
    # Impl FIRST, then config: the write gate keys off the CONFIG registry, so if a
    # later step failed, an executor with no config is inert (the kind isn't accepted),
    # whereas a config with no executor would accept writes that then permanently ERROR
    # at the drain. Register the fail-safe direction. (This ordering discipline differs
    # from register_source's pre-validate-then-mutate on purpose: there the second
    # registry can raise on a bad payload, so it's pre-checked; here both steps are
    # simple dict writes that only raise on the built-in guard, so fail-safe ORDER is
    # the right tool. Both leave no half-usable kind.)
    register(action)
    config_registry.register(config)
    if result is not None:
        config_registry.register_result(action.kind, result)
