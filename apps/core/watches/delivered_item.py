"""What a delivery sent for one feed item: its entry in the stored body, read back
for a run's drawer and `magpie activity get`.

Two halves. What a delivery kind implements, beside its body builder (so one
module owns a body's format both ways): `delivered_item(delivery_body, *, key)`
to read one feed item's entry (`feed_item_entry` finds it) and, for a kind whose step
lists its fields in an order, `delivered_item_order(config)`. Both are optional and off
the Action protocol, like the batch limits; `check_delivered_item_hooks` refuses a
plugin's that can't take the call when it registers. And what the run detail
calls: `delivered_item_reader_for` (does this kind's body read back?), `delivered_item_order`
and `delivered_item_values` (this feed item's fields as text).
"""

from __future__ import annotations

import inspect
import json
import logging
from typing import Any, Protocol

from pydantic import ValidationError as PydanticValidationError

from openmagpie_schema.watch import RUN_DELIVERED_ITEM_VALUE_LENGTH
from watches.models import WatchAction, WatchActionDelivery, WatchActionRun
from watches.registry import load_config

logger = logging.getLogger("watches")


# Optional on a delivery kind whose body can be read back: `delivered_item(
# delivery_body, *, key)` returns one feed item's fields as that body carried them
# (None when the body has no entry for it; raises DeliveryBodyShapeError or a
# pydantic ValidationError when it isn't the kind's shape). Defined beside the
# kind's body builder, so one module owns a body's format both ways. Off the
# Action protocol like the batch limits; `delivered_item_reader` reads it.
class DeliveredItemReader(Protocol):
    def __call__(self, delivery_body: dict[str, Any], /, *, key: str) -> dict[str, Any] | None: ...


def delivered_item_reader(action: object) -> DeliveredItemReader | None:
    """An action's reader for what its delivery sent, None when it has none
    (a plugin's body has its own shape unless it brings a reader)."""
    return getattr(action, "delivered_item", None)


# Optional beside `delivered_item`, on a kind whose step lists the fields it
# sends in an order: `delivered_item_order(config)` returns that order, which "what it
# sent" follows first. No built-in kind has one (their steps send maps, stored as
# jsonb, which keeps no entry order); a plugin's may. A kind without one has its fields
# go by name. `delivered_item_order_of` reads it.
class DeliveredItemOrder(Protocol):
    def __call__(self, config: Any, /) -> list[str]: ...


def delivered_item_order_of(action: object) -> DeliveredItemOrder | None:
    """An action's field order for what its delivery sent, None when its
    step keeps none."""
    return getattr(action, "delivered_item_order", None)


# Each optional hook, with the call the run detail makes to it: a hook an
# action has must take that call, or every drawer of its kind would fail.
_DELIVERED_ITEM_HOOKS: tuple[tuple[str, tuple[Any, ...], dict[str, Any]], ...] = (
    ("delivered_item", ({},), {"key": ""}),
    ("delivered_item_order", (None,), {}),
)


def check_delivered_item_hooks(action: object) -> None:
    """Refuse an action whose `delivered_item` / `delivered_item_order`, when it has one,
    isn't a method taking the run detail's call (checked by binding the call
    to its signature, not by running it), so a plugin's mistake fails when it
    registers, not on every drawer of its kind. Raises ValueError naming it."""
    for name, args, kwargs in _DELIVERED_ITEM_HOOKS:
        hook = getattr(action, name, None)
        if hook is None:
            continue
        if not callable(hook):
            raise ValueError(f"{type(action).__name__}.{name} must be a method, got {hook!r}")
        try:
            inspect.signature(hook).bind(*args, **kwargs)
        except TypeError as exc:
            raise ValueError(f"{type(action).__name__}.{name} can't take the run detail's call: {exc}") from exc


class DeliveryBodyShapeError(ValueError):
    """A delivery body without its kind's list of entries."""


def feed_item_entry(
    delivery_body: dict[str, Any], /, *, entries: str, key_field: str, key: str
) -> dict[str, Any] | None:
    """One feed item's raw entry in a delivery body: the first of its `entries`
    list (OpenBower's `rows`, a webhook's `items`) whose `key_field` is `key`,
    or None when it has none for the item. Found before any validation, so a
    reader validates only the match with its entry model, not every row of a
    batch of up to a thousand.

    The first match: two feed items with the same source_kind:external_id
    (the same item from two of a watch's feeds) can share a batch and read the same
    entry.
    That's the receiver's view too (it dedups on the key), so the drawer shows
    what landed for it. Raises DeliveryBodyShapeError when the delivery body
    has no `entries` list."""
    found = delivery_body.get(entries)
    if not isinstance(found, list):
        raise DeliveryBodyShapeError(f"no {entries} list")
    return next((e for e in found if isinstance(e, dict) and e.get(key_field) == key), None)


def delivered_item_reader_for(kind: str, /) -> DeliveredItemReader | None:
    """The reader for what a `kind`'s delivery sent (OpenBower's and the
    webhook's are built in, beside their body builders; a plugin's when it
    brings one), None for a kind that has none or isn't registered. A run of
    a kind with no reader has no `delivered_item`, and its body isn't loaded at all."""
    # Imported here: the action registry imports the kinds, which import this
    # module for `feed_item_entry`.
    from watches.actions import registry as actions_registry

    try:
        return delivered_item_reader(actions_registry.get(kind))
    except KeyError:
        return None


def delivered_item_order(action: WatchAction | None, /) -> list[str]:
    """The field order a run's "what it sent" follows first: the one the
    step's kind keeps (`delivered_item_order` beside its `delivered_item`, a
    plugin's). A kind that keeps none (every built-in: OpenBower's `columns` and
    a webhook's `fields` are mappings, stored as jsonb, which keeps keys by
    length, not as entered) has its fields go by name (`delivered_item_values`).
    Empty for a removed step, a kind that isn't registered, or a config that
    doesn't parse."""
    if action is None:
        return []
    from watches.actions import registry as actions_registry  # see delivered_item_reader_for

    try:
        order_of = delivered_item_order_of(actions_registry.get(str(action.kind)))
        if order_of is None:
            return []
        config = load_config(action)
    except (KeyError, PydanticValidationError):
        return []
    order = order_of(config)
    # A plugin's hook is checked for its call at registration, not its answer.
    if not isinstance(order, list) or not all(isinstance(name, str) for name in order):
        logger.warning(
            "step %s has a delivered_item_order that isn't field names (kind=%s); ignoring it: %r",
            action.id,
            action.kind,
            order,
        )
        return []
    return order


def delivered_item_values(
    kind: str,
    delivery_body: dict[str, Any],
    /,
    *,
    key: str,
    order: list[str] | None = None,
    delivery_id: str = "",
) -> dict[str, str | None] | None:
    """What a delivery sent for one feed item, as name / value text, read out of
    the delivery body (the JSON the attempt sent, `request_payload`) by the
    kind's own reader (`delivered_item_reader_for`), in memory: a drawer reads one run at
    a time. The body is read whole: an OpenBower push is capped at
    BOWER_MAX_PUSH_BYTES, but a webhook digest has no byte cap (up to
    DIGEST_MAX_BATCH_ITEMS items, each its whole data when the step sends every
    field), so a large digest costs its full size per drawer open.

    A non-text value reads as its JSON (accents kept); a field sent as null or
    empty as None (nothing went in it); each value cut at
    RUN_DELIVERED_ITEM_VALUE_LENGTH, ending in "…" when it was. In `order` first
    (`delivered_item_order`), then by name. None when the body has no entry for the
    item, or its entry isn't the kind's shape, or a plugin's reader answers with
    something other than fields (each logged by `delivery_id`). A
    kind with no reader raises ValueError, so a caller that skips
    `delivered_item_reader_for` fails loudly."""
    reader = delivered_item_reader_for(kind)
    if reader is None:
        raise ValueError(f"no reader for a {kind!r} delivery body (see delivered_item_reader_for)")
    try:
        fields = reader(delivery_body, key=key)
    except (PydanticValidationError, DeliveryBodyShapeError) as exc:
        logger.warning(
            "delivery %s has a body that doesn't parse (kind=%s); showing nothing sent: %s", delivery_id, kind, exc
        )
        return None
    if fields is None:
        return None
    # A plugin's reader is checked for its call at registration, not its answer.
    if not isinstance(fields, dict):
        logger.warning(
            "delivery %s has a reader that returned %s (kind=%s); showing nothing sent",
            delivery_id,
            type(fields).__name__,
            kind,
        )
        return None
    # The body's own key order is lost (it's stored as jsonb, which keeps keys
    # by length): `order`'s fields first, as listed, then the rest by name.
    first = [name for name in order or [] if name in fields]
    rest = sorted(str(name) for name in fields if name not in first)
    return {name: _delivered_text(fields[name]) for name in [*first, *rest]}


def _delivered_text(value: Any) -> str | None:
    """One sent value as text for the drawer: None for nothing sent (null or
    empty), a non-text value as its JSON, cut with "…" past
    RUN_DELIVERED_ITEM_VALUE_LENGTH so a cut never reads as the whole of what went out."""
    if value is None or value == "":
        return None
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    if len(text) <= RUN_DELIVERED_ITEM_VALUE_LENGTH:
        return text
    return text[: RUN_DELIVERED_ITEM_VALUE_LENGTH - 1] + "…"


def delivered_item_for(
    run: WatchActionRun, delivery: WatchActionDelivery | None, action: WatchAction | None
) -> dict[str, str | None] | None:
    """A run's delivered item: its feed item as the run's latest attempt
    carried it, by the key the attempt recorded for it (so it outlives the
    item), in the step's own field order where it keeps one. None without a
    delivery, for a kind with no reader (checked first: the run detail reads
    such an attempt without its body or keys, so neither is touched), for an
    attempt with no key for the item (one sent before keys were recorded,
    whose item was already pruned), or when the body has no entry for it."""
    if delivery is None or delivered_item_reader_for(str(run.kind)) is None:
        return None
    key = delivery.entry_keys.get(str(run.feed_item_id), "")
    if not key:
        return None
    return delivered_item_values(
        str(run.kind),
        delivery.request_payload,
        key=key,
        order=delivered_item_order(action),
        delivery_id=str(delivery.id),
    )
