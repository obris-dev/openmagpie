"""Shared base for the DELIVERY kinds (webhook, bower, slack, log): cadence + digest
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
    # A client older than input maps leaves `fields` out (an OpenBower's
    # required `columns` is always sent, so it isn't kept this way).
    KEPT_WHEN_SAVED: ClassVar[Mapping[str, str]] = {INPUT_MAP_FIELD: "`fields: {}` to send the whole item"}

    fields: dict[InputKey, InputRef] = Field(default_factory=dict, max_length=INPUT_MAP_MAX_ENTRIES)

    @model_validator(mode="before")
    @classmethod
    def _refuse_include_fields(cls, data: Any) -> Any:
        """Refuse `include_fields`, the older way to write `fields`, rather than
        let it be dropped: config models ignore a key they don't know, so a
        saved list would vanish and the step would send the whole item. Only
        `[]` passes (a CLI from before `fields` sends it on every save; it
        meant the whole item, as an empty map does), and is dropped."""
        if not isinstance(data, Mapping) or "include_fields" not in data:
            return data
        if data["include_fields"] != []:
            raise ValueError(
                "include_fields is now fields: write fields: {title: title, url: url} for include_fields: [title, url]"
            )
        return {key: value for key, value in data.items() if key != "include_fields"}

    def input_map(self) -> Mapping[str, InputRef]:
        """`fields`: empty, the item as it is."""
        return self.fields
