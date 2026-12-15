"""Shared base for the DELIVERY kinds (webhook, bower, log): cadence + digest
window length, and (`DeliveryItemFields`) what a delivery of the item's fields sends.
The FILTER kind (semantic_filter) doesn't deliver, so it doesn't carry these."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, ClassVar

from pydantic import BaseModel, Field, model_validator

from openmagpie_schema.watch_enums import DeliveryCadence

from ._inputs import INPUT_MAP_MAX_ENTRIES, InputKey, InputRef
from .base import WatchActionConfigBase


class DeliveryCadenceFields(BaseModel):
    """`delivery` is the cadence: INSTANT fires per item, DIGEST batches a
    fixed window (anchored at the first item) into one emission.
    `digest_interval_seconds` is that window's length. Shared by every
    delivery config and by any request that sets a delivery's cadence
    before its config exists (connect-bower), so both refuse alike.

    Two-layer validation: the PRESENCE rule (DIGEST requires a positive
    interval) is a pure structural invariant enforced here, so the CLI gets
    local feedback without a server round-trip. The MAGNITUDE bound (the
    min/max seconds) is settings-coupled and lives in server policy
    (`watches.policy.enforce_digest_interval`)."""

    delivery: DeliveryCadence = DeliveryCadence.INSTANT
    digest_interval_seconds: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def _digest_requires_interval(self) -> DeliveryCadenceFields:
        # Asymmetric on purpose: DIGEST needs a positive interval, but INSTANT
        # with a nonzero interval is TOLERATED (the field is ignored when
        # instant), so flipping digest->instant doesn't force clearing it.
        if self.delivery == DeliveryCadence.DIGEST and self.digest_interval_seconds <= 0:
            raise ValueError("digest_interval_seconds must be > 0 when delivery is digest")
        return self

    def is_digest(self) -> bool:
        return self.delivery == DeliveryCadence.DIGEST


class DeliveryConfigBase(WatchActionConfigBase, DeliveryCadenceFields):
    """A delivery kind's config: the shared cadence plus its own fields."""

    def delivery_label(self) -> str:
        """Human cadence for the CLI summary."""
        return f"digest/{self.digest_interval_seconds}s" if self.is_digest() else "instant"


class DeliveryItemFields(BaseModel):
    """What a delivery that sends the item's fields sends (Webhook, Log):
    `fields` maps each key it sends to its input (`_inputs`: an item field, or
    another step's output by `{"step", "field"}`), exactly what's sent; empty,
    the item as it is."""

    INPUT_MAP_FIELD: ClassVar[str] = "fields"

    fields: dict[InputKey, InputRef] = Field(default_factory=dict, max_length=INPUT_MAP_MAX_ENTRIES)

    @model_validator(mode="before")
    @classmethod
    def _fold_include_fields(cls, data: Any) -> Any:
        """`include_fields`, the older way to write the same: a list of item
        fields, read as a map of each to itself. Still taken on input so a CLI
        from before `fields` keeps working (config models ignore a key they
        don't know, so it would otherwise be dropped and the step would send
        the whole item); never stored or returned. Its names then go through
        `fields`' own limits."""
        if not isinstance(data, dict) or "include_fields" not in data:
            return data
        data = dict(data)
        names = data.pop("include_fields")
        if not names:
            return data
        if not isinstance(names, list):
            raise ValueError("include_fields is a list of item field names")
        if data.get("fields"):
            raise ValueError("set fields; include_fields is the older way to write the same")
        data["fields"] = {name: name for name in names}
        return data

    def input_map(self) -> Mapping[str, InputRef]:
        """`fields`: empty, the item as it is."""
        return self.fields
