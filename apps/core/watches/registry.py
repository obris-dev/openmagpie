"""WatchAction kind -> typed config class, with the parse/validate/load
family.

The watches analogue of `feeds.registry`, same shape: a `kind -> config
class` dict, and `parse_config` is the ONE place
`get_config_class(kind).model_validate(...)` is called. `kind` is passed
explicitly (it lives on the WatchAction row / write envelope, NOT inside
the `config` blob), so the blob is the pure kind-specific shape.
"""

from typing import Any

from pydantic import BaseModel

from common.models import reject_bad_plugin_kind
from openmagpie_schema.masking import REDACTED
from openmagpie_schema.watch_actions import (
    BowerConfig,
    ExtractConfig,
    LogConfig,
    SemanticFilterConfig,
    SlackConfig,
    WatchActionConfigBase,
    WebhookConfig,
)
from watches.models import WatchAction
from watches.policy import PolicyError, enforce_action_policy

_REGISTRY: dict[str, type[WatchActionConfigBase]] = {
    SemanticFilterConfig.CONFIG_KIND: SemanticFilterConfig,
    ExtractConfig.CONFIG_KIND: ExtractConfig,
    WebhookConfig.CONFIG_KIND: WebhookConfig,
    BowerConfig.CONFIG_KIND: BowerConfig,
    SlackConfig.CONFIG_KIND: SlackConfig,
    LogConfig.CONFIG_KIND: LogConfig,
}

# The core kinds, captured before any plugin registers. A plugin may NOT replace
# one (that would silently reshape a built-in's validation); registering one raises.
_BUILTIN_KINDS = frozenset(_REGISTRY)


def check_config_class(config_cls: type[WatchActionConfigBase]) -> None:
    """Raise when a kind's inputs or outputs can't be used: it gives outputs
    (`output_fields`) without reading them off a run (`output_values`), or the
    reverse, so every run would read as `no_value`; or it takes inputs
    (`input_map`) without naming the config key they're under
    (`INPUT_MAP_FIELD`, where a refusal of one points), or names one it doesn't
    have; or keeps a setting from older clients (`KEPT_WHEN_SAVED`) that isn't
    one of its fields, which would never be refused; or names a resource's id
    or its own target (`RESOURCE_FIELD`, `OWN_TARGET_FIELDS`) by a key that
    isn't one of its fields, or one without the other. A plugin's kind is
    checked as it registers; the built-in kinds by a test."""
    base = WatchActionConfigBase
    gives = config_cls.output_fields is not base.output_fields
    reads = config_cls.output_values.__func__ is not base.output_values.__func__
    if gives != reads:
        raise ValueError(f"{config_cls.__name__} overrides one of output_fields / output_values but not the other")
    if config_cls.input_map is not base.input_map:
        field = config_cls.INPUT_MAP_FIELD
        if field not in config_cls.model_fields:
            raise ValueError(f"{config_cls.__name__}.INPUT_MAP_FIELD {field!r} names none of its fields")
    for key in config_cls.KEPT_WHEN_SAVED:
        if key not in config_cls.model_fields:
            raise ValueError(f"{config_cls.__name__}.KEPT_WHEN_SAVED {key!r} names none of its fields")
    if bool(config_cls.RESOURCE_FIELD) != bool(config_cls.OWN_TARGET_FIELDS):
        raise ValueError(f"{config_cls.__name__} sets one of RESOURCE_FIELD / OWN_TARGET_FIELDS but not the other")
    for key in (config_cls.RESOURCE_FIELD, *config_cls.OWN_TARGET_FIELDS):
        if key and key not in config_cls.model_fields:
            raise ValueError(f"{config_cls.__name__} names {key!r} as a target field, but has no such field")


# Optional per-kind result schema. A kind registered via
# `watches.actions.registry.register_action(..., result=...)` lands here, and both
# terminal paths (the instant drain and the digest flush) then validate a SUCCEEDED
# run's result against it (so a consumer can rely on the shape). Empty for built-ins
# and result-less plugins -> no enforcement, preserving the "result is the action's
# responsibility" default.
_RESULT_REGISTRY: dict[str, type[BaseModel]] = {}


def register_result(kind: str, result_cls: type[BaseModel]) -> None:
    """Register the result schema for `kind` (used by `register_action`). Refuses a
    built-in kind: a direct call with e.g. "log" would start ERRORING built-in runs
    whose result doesn't match the imposed schema (unreachable via `register_action`,
    which rejects a built-in kind up front, but this is public)."""
    if kind in _BUILTIN_KINDS:
        raise ValueError(f"{kind!r} is a built-in action kind; its result shape is fixed and can't be plugin-enforced")
    _RESULT_REGISTRY[kind] = result_cls


def enforce_result(kind: str, result: dict[str, Any]) -> None:
    """Validate a run's `result` against `kind`'s registered result schema, if one
    exists. Raises PydanticValidationError on a mismatch; a no-op for a kind with no
    registered result schema (so built-ins and result-less kinds are unaffected)."""
    result_cls = _RESULT_REGISTRY.get(kind)
    if result_cls is not None:
        result_cls.model_validate(result)


def register(config_cls: type[WatchActionConfigBase]) -> None:
    """Register the config class for its CONFIG_KIND.

    A plugin hook (see plugins/README.md) calls this at startup to add a new
    action kind, paired with `watches.actions.registry.register(impl)`. Raises if
    CONFIG_KIND is empty, or names a built-in kind (a plugin can't silently reshape
    a core default; pick a distinct kind). Returns None, like the impl + connector
    register() functions."""
    kind = config_cls.CONFIG_KIND
    reject_bad_plugin_kind(
        kind, builtin_kinds=_BUILTIN_KINDS, noun="action", owner=f"{config_cls.__name__}.CONFIG_KIND"
    )
    check_config_class(config_cls)
    existing = _REGISTRY.get(kind)
    if existing is not None and existing is not config_cls:
        # Fail loud on a genuine collision (two plugins claiming the same kind); a
        # re-register of the identical class is idempotent. Silent last-wins would route
        # writes to whichever hook loaded last.
        raise ValueError(f"action kind {kind!r} is already registered by {existing.__name__}")
    _REGISTRY[kind] = config_cls


def known_kinds() -> frozenset[str]:
    """The kinds the server accepts on a write ; gates check membership for a
    clean "unknown kind" 400 before handing off. A FUNCTION, not a constant: a
    plugin registers its kind during app-ready (startup), so a value captured at
    an importer's import time would miss it. Read it live at request time."""
    return frozenset(_REGISTRY)


def get_config_class(kind: str) -> type[WatchActionConfigBase]:
    """Raises KeyError if `kind` has no registered config class."""
    return _REGISTRY[kind]


def parse_config(kind: str, data: dict) -> WatchActionConfigBase:
    """kind + raw `config` dict -> typed config, SHAPE ONLY (no policy).
    The ONE place `get_config_class(kind).model_validate(...)` is called.

    Raises KeyError on an unknown kind (caller gates with known_kinds()
    first) or PydanticValidationError on a shape violation."""
    return get_config_class(kind).model_validate(data)


def validate_config(kind: str, data: dict) -> WatchActionConfigBase:
    """Untrusted input -> policy-safe typed config: parse_config (shape) +
    enforce_action_policy fused so a callsite can't forget the policy
    half. For WRITES where the returned object is what persists.

    Raises KeyError (unknown kind), PydanticValidationError (shape), or
    PolicyError (policy)."""
    return enforce_action_policy(parse_config(kind, data))


def load_config(action: WatchAction) -> WatchActionConfigBase:
    """At-rest action -> typed config, shape only (stored data is already
    normalized, so no policy). `kind` comes from the row's column."""
    return parse_config(str(action.kind), action.config or {})


def masked_secret_refusal(kind: str) -> str:
    """Why a new step can't carry a masked secret: nothing to restore it from."""
    return f"{kind!r} action has a masked secret ({REDACTED}) and nothing to restore it from; provide the real value"


def merge_config(kind: str, data: dict, prior: WatchActionConfigBase | None) -> WatchActionConfigBase:
    """Write-path validate for a step's config: parse (shape) ->
    merge_preserving(prior) -> policy. `prior` is the at-rest config of the
    action being replaced, or None for a new one (a single add, a new step in
    a chain replace; an action's kind is fixed once it exists), which can't
    carry a masked secret: refused here, the one place every write passes. merge_preserving restores edit-round-trip state the submitted
    config must not reset (a redacted secret the operator left masked) ;
    today's semantic_filter has none and returns self, but the contract is
    wired so secret-bearing kinds (webhook/log) work without touching this.

    Mirrors `feeds.FeedService.build_update`. A merge refusal surfaces as
    PolicyError (-> 400), never a 500. Raises KeyError (unknown kind),
    PydanticValidationError (shape), or PolicyError (policy / merge)."""
    submitted = parse_config(kind, data)
    if prior is None:
        # Nothing to restore a masked secret (`***`, a masked URL) from: saved
        # as sent, it would BE the secret. Checked before policy, so a masked
        # URL is refused as masked, not as an unsafe URL.
        if submitted.has_masked_secret():
            raise PolicyError(masked_secret_refusal(kind))
        return enforce_action_policy(submitted)
    try:
        submitted = submitted.merge_preserving(prior)
    except ValueError as exc:
        raise PolicyError(str(exc), getattr(exc, "field", None)) from exc
    return enforce_action_policy(submitted)
