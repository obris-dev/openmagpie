"""WatchItemFieldsService: the fields a watch's items have.

Every field the source kinds in the watch's feeds declare on their payload
class (the shared `SourcePayload` fields first, in `LEADING_FIELDS` order,
then each kind's own), less the item's plumbing. What a step can take from
the item (`StepInputsService.options`), and what OpenBower's columns are
picked from (the bower connect's `columns_for`, given the ones a cell can
hold). Reads the watch's feeds and their sources, never an item.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from functools import cached_property
from typing import Any

from pydantic import BaseModel

from feeds.services import FeedService, SourceService
from sources.payload_registry import class_for_source
from sources.payloads import SourcePayload
from watches.models import Watch

from .watches import WatchService

# The item's plumbing, not its content: the row's own id rides as its key,
# and the rest name where it came from.
PLUMBING_FIELDS = frozenset({"kind", "external_id", "source", "parent_external_id"})
# The fields every source shares lead, in this order; each source's own follow.
LEADING_FIELDS = ("title", "content", "url", "external_url", "author", "occurred_at")


@dataclass(frozen=True)
class ItemField:
    """One field a watch's items have: its name, a label to show, and the
    type its payload class declares (for a caller that narrows, e.g. to the
    fields a cell can hold)."""

    name: str
    label: str
    annotation: Any


def declared_fields(payloads: Sequence[type[BaseModel] | None]) -> list[ItemField]:
    """The fields `payloads` declare (a kind with no payload class adds none),
    less the item's plumbing: the shared ones first, in `LEADING_FIELDS`
    order, then each payload's own in the order they come. A name declared
    twice keeps its first type."""
    declared: dict[str, Any] = {}
    for payload in payloads:
        if payload is None:
            continue
        for name, info in payload.model_fields.items():
            if name not in PLUMBING_FIELDS:
                declared.setdefault(name, info.annotation)
    names = [name for name in LEADING_FIELDS if name in declared]
    names += [name for name in declared if name not in names]
    return [ItemField(name=name, label=field_label(name), annotation=declared[name]) for name in names]


def field_label(field: str) -> str:
    """`external_url` -> `External url`."""
    words = field.replace("_", " ")
    return words[:1].upper() + words[1:]


class WatchItemFieldsService:
    """Account-scoped: the fields a watch's items have."""

    def __init__(self, *, account_id: str) -> None:
        if not account_id:
            raise ValueError("WatchItemFieldsService requires account_id")
        self.account_id = account_id

    @cached_property
    def watch_svc(self) -> WatchService:
        return WatchService(account_id=self.account_id)

    @cached_property
    def feed_svc(self) -> FeedService:
        return FeedService(account_id=self.account_id)

    @cached_property
    def source_svc(self) -> SourceService:
        return SourceService(account_id=self.account_id)

    def source_kinds(self, watch: Watch) -> list[str]:
        """The source kinds in the watch's feeds, in order. A deleted feed's
        subscription can outlive it (the trigger skips it too), so only the
        feeds still there count. Three queries whatever the watch holds: its
        feeds, those still there, and their kinds grouped."""
        feed_ids = self.watch_svc.feed_ids(watch)
        there = self.feed_svc.get_many(feed_ids)
        return self.source_svc.kinds(feed_id for feed_id in feed_ids if feed_id in there)

    def fields(self, watch: Watch) -> list[ItemField]:
        """Every field the watch's items have; none when its feeds have no
        sources (nothing produces items)."""
        kinds = self.source_kinds(watch)
        if not kinds:
            return []
        return declared_fields([SourcePayload, *(class_for_source(kind) for kind in kinds)])
