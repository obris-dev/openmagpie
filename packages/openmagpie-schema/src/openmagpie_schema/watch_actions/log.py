"""The log kind: server-log delivery config + result. No secrets."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, ClassVar

from pydantic import BaseModel, Field, field_validator, model_validator

from openmagpie_schema.watch_enums import WatchActionKind

from ._delivery import DeliveryConfigBase
from ._values import MissingValue, ValueRef, check_value_map
from .base import WatchActionConfigBase, WatchActionConfigSummary


class LogConfig(DeliveryConfigBase):
    """Config for a WatchAction with kind == 'log'.

    Writes the item to the server log under `prefix`. `fields` maps each key
    it sends to its value (`_values`: an item field, or another step's value
    by `{"step", "field"}`); set, it is exactly what's sent, and
    `include_fields` (an item field whitelist, empty = all, as before) must be
    empty. `delivery` / `digest_interval_seconds` (from the base) pick
    instant vs batched. No
    secrets, so the dump is plain and an edit replaces wholesale.

    Digest log delivery is best-effort AT-LEAST-ONCE: a crash after the batch
    is logged but before it's marked done re-logs the line on the next flush
    (a log line carries no idempotency key to dedup on, unlike webhook). A
    duplicate log line is harmless ; don't treat the log as an exactly-once
    record."""

    VALUE_MAP_FIELD: ClassVar[str] = "fields"
    CONFIG_KIND: ClassVar[str] = WatchActionKind.LOG.value

    prefix: str = "[watch]"
    include_fields: list[str] = Field(default_factory=list)
    fields: dict[str, ValueRef] = Field(default_factory=dict)

    model_config = {"extra": "ignore"}

    @field_validator("fields")
    @classmethod
    def _validate_fields(cls, v: dict[str, ValueRef]) -> dict[str, ValueRef]:
        check_value_map(v)
        return v

    @model_validator(mode="after")
    def _one_way_to_pick(self) -> LogConfig:
        if self.fields and self.include_fields:
            raise ValueError("set fields or include_fields, not both")
        return self

    def value_map(self) -> Mapping[str, ValueRef]:
        return self.fields

    def redacted_dump(self) -> dict[str, Any]:
        """No secrets in a log action, so a plain dump is safe."""
        return self.model_dump(mode="json")

    def summary(self) -> WatchActionConfigSummary:
        return WatchActionConfigSummary(detail=f"log {self.prefix} ({self.delivery_label()})")

    def merge_preserving(self, prior: WatchActionConfigBase) -> LogConfig:
        """Nothing to carry forward: no secrets, the submitted config wins."""
        return self


class LogResult(BaseModel):
    """Result a log run writes: the line it emitted (kept for the audit), and
    the mapped step values it went without, and why."""

    rendered: str = ""
    missing: list[MissingValue] = Field(default_factory=list)
