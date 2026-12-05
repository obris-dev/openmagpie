"""Changing a feed's sources a batch at a time (`SourceService.check` / `add` /
`remove_many`): split from sources.py, which owns the whole-set replace.

A batch is checked row by row, so every problem belongs to the row that has
it: a shape error, a connector the server can't run, an unsafe URL, a source
the feed already has, a repeat within the batch. Adding never edits: a row
already on the feed is skipped, and a change to a source is a remove + add.
"""

from __future__ import annotations

import builtins
from collections.abc import Iterable
from typing import TYPE_CHECKING, Any

from django.db import transaction
from pydantic import ValidationError as PydanticValidationError

from common.locks import feed_set_lock
from common.pydantic_errors import pydantic_errors_to_drf
from feeds.models import Feed, Source
from feeds.policy import PolicyError, default_and_enforce_source_watermark, validate_source_specs
from openmagpie_schema.feed import SourceInput
from openmagpie_schema.feed_sources import (
    SourceAddResult,
    SourceCheckRow,
    SourceCheckStatus,
    SourceRemoveResult,
)

from ._source_rows import ConcurrentSetSourcesError, _hash_spec, new_source_row


class InvalidSourceBatch(Exception):
    """A batch with at least one invalid row: nothing was added. Carries the
    checked rows so the caller can show which ones and why."""

    def __init__(self, rows: builtins.list[SourceCheckRow]) -> None:
        super().__init__("some sources can't be added")
        self.rows = rows


def _row_error(exc: PydanticValidationError) -> str:
    """One readable line for a row's shape errors: `url: ...; name: ...`, the
    field named by its last path segment (the row's own `spec.rss.` prefix says
    nothing a person needs)."""
    parts = []
    for path, messages in pydantic_errors_to_drf(exc).items():
        field = path.rsplit(".", 1)[-1]
        parts.append(f"{field}: {messages[0]}" if field != "__root__" else messages[0])
    return "; ".join(parts)


class SourceBatchMixin:
    """Mixed into `SourceService`, which provides `self.account_id` and the
    helpers stubbed under TYPE_CHECKING below (checker-only declarations; at
    runtime the MRO resolves them to the service's real methods)."""

    account_id: str

    if TYPE_CHECKING:

        def _scoped(self, feed: Feed) -> Any: ...
        def _assert_curated(self, feed: Feed) -> None: ...

    def check(
        self, feed: Feed | None, rows: Iterable[Any]
    ) -> tuple[builtins.list[SourceCheckRow], builtins.dict[str, SourceInput]]:
        """What adding `rows` to `feed` would do, row by row (no feed: the
        new-feed page, where nothing is `exists`). Returns the checked rows and
        the `new` ones by spec hash, ready to save."""
        existing: set[str] = set()
        if feed is not None:
            self._assert_curated(feed)
            existing = set(self._scoped(feed).values_list("spec_hash", flat=True))
        checked: builtins.list[SourceCheckRow] = []
        new: builtins.dict[str, SourceInput] = {}
        first_row: builtins.dict[str, int] = {}
        for index, raw in enumerate(rows):
            try:
                item = SourceInput.model_validate(raw)
            except PydanticValidationError as exc:
                checked.append(SourceCheckRow(index=index, status=SourceCheckStatus.INVALID, error=_row_error(exc)))
                continue
            display = item.spec.display()
            try:
                # The same guards feed create and `set_sources` run, one spec at a
                # time so a refusal names its row.
                validate_source_specs([item.spec])
                default_and_enforce_source_watermark(item.last_event_at)
            except PolicyError as exc:
                checked.append(
                    SourceCheckRow(index=index, status=SourceCheckStatus.INVALID, display=display, error=str(exc))
                )
                continue
            spec_hash = _hash_spec(item.spec)
            if spec_hash in existing:
                status, error = SourceCheckStatus.EXISTS, ""
            elif spec_hash in first_row:
                status, error = SourceCheckStatus.DUPLICATE, f"Same as row {first_row[spec_hash] + 1}"
            else:
                status, error = SourceCheckStatus.NEW, ""
                first_row[spec_hash] = index
                new[spec_hash] = item
            checked.append(SourceCheckRow(index=index, status=status, display=display, error=error))
        return checked, new

    def add(self, feed: Feed, rows: Iterable[Any], *, dry_run: bool = False) -> SourceAddResult:
        """Add the batch's `new` rows to `feed` in one go, skipping those it
        already has and repeats. Refuses the whole batch (`InvalidSourceBatch`)
        if any row is invalid, so nothing half-lands. A real add checks under
        the feed's set lock, so its answer is what it did."""
        self._assert_curated(feed)
        rows = builtins.list(rows)
        if dry_run:
            checked, new = self.check(feed, rows)
            count = self._scoped(feed).count()
            return SourceAddResult(rows=checked, added=len(new), source_count=count + len(new), dry_run=True)
        with feed_set_lock(str(feed.id)) as acquired:
            if not acquired:
                raise ConcurrentSetSourcesError(
                    f"another source change is in progress for feed {feed.id}; retry in a moment"
                )
            with transaction.atomic():
                checked, new = self.check(feed, rows)
                if any(row.status == SourceCheckStatus.INVALID for row in checked):
                    raise InvalidSourceBatch(checked)
                Source.objects.bulk_create(
                    [new_source_row(self.account_id, feed, spec_hash, item) for spec_hash, item in new.items()],
                    ignore_conflicts=True,
                )
                count = self._scoped(feed).count()
        return SourceAddResult(rows=checked, added=len(new), source_count=count)

    def remove_many(self, feed: Feed, ids: Iterable[str]) -> SourceRemoveResult:
        """Remove these sources from `feed` (their polling positions go with
        them; their items stay). Ids that aren't this feed's are ignored."""
        self._assert_curated(feed)
        with feed_set_lock(str(feed.id)) as acquired:
            if not acquired:
                raise ConcurrentSetSourcesError(
                    f"another source change is in progress for feed {feed.id}; retry in a moment"
                )
            with transaction.atomic():
                removed, _ = self._scoped(feed).filter(id__in=builtins.list(ids)).delete()
                count = self._scoped(feed).count()
        return SourceRemoveResult(removed=removed, source_count=count)
