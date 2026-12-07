"""A batch of a feed's sources (`SourceService.check` / `remove_many`): split
from sources.py, which owns the whole-set replace that saves a batch.

A batch is checked row by row, so every problem belongs to the row that has
it: a shape error, a connector the server can't run (or hasn't set up), an
unsafe URL, a repeat within the batch.
"""

from __future__ import annotations

import builtins
from collections.abc import Iterable
from itertools import batched
from typing import TYPE_CHECKING, Any

from django.db import transaction
from pydantic import ValidationError as PydanticValidationError

from common.db import ID_IN_CHUNK
from common.pydantic_errors import ROOT_KEY, pydantic_errors_to_drf
from feeds.models import Feed
from feeds.policy import PolicyError, default_and_enforce_source_watermark, setup_problems, validate_source_specs
from openmagpie_schema.feed import SourceInput
from openmagpie_schema.feed_sources import SourceCheckRow, SourceCheckStatus, SourceRemoveResult

from ._source_rows import _hash_spec, source_set_locked


def _row_error(exc: PydanticValidationError) -> str:
    """One readable line for a row's shape errors: `url: ...; name: ...`, the
    field named by its last path segment (the row's own `spec.rss.` prefix says
    nothing a person needs)."""
    parts = []
    for path, messages in pydantic_errors_to_drf(exc).items():
        field = path.rsplit(".", 1)[-1]
        parts.append(f"{field}: {messages[0]}" if field != ROOT_KEY else messages[0])
    return "; ".join(parts)


class SourceBatchMixin:
    """Mixed into `SourceService`, which provides `self.account_id` and the
    helpers stubbed under TYPE_CHECKING below (checker-only declarations; at
    runtime the MRO resolves them to the service's real methods)."""

    account_id: str

    if TYPE_CHECKING:

        def _scoped(self, feed: Feed) -> Any: ...
        def _assert_curated(self, feed: Feed) -> None: ...

    def check(self, rows: Iterable[Any]) -> builtins.list[SourceCheckRow]:
        """What saving `rows` would do, row by row: each validated on its own
        (shape, then the same guards feed create and `set_sources` run), so a
        refusal names its row; repeats of an earlier row are `duplicate`."""
        # Shape first, every row; then each kind's setup, asked once for the
        # batch; then each row's guards against those answers.
        parsed: builtins.list[SourceInput | str] = []
        for raw in rows:
            try:
                parsed.append(SourceInput.model_validate(raw))
            except PydanticValidationError as exc:
                parsed.append(_row_error(exc))
        setup = setup_problems(item.spec.kind for item in parsed if isinstance(item, SourceInput))

        checked: builtins.list[SourceCheckRow] = []
        first_row: builtins.dict[str, int] = {}
        for index, item in enumerate(parsed):
            if isinstance(item, str):
                checked.append(SourceCheckRow(index=index, status=SourceCheckStatus.INVALID, error=item))
                continue
            display = item.spec.display()
            try:
                validate_source_specs([item.spec], setup=setup)
                default_and_enforce_source_watermark(item.last_event_at)
            except PolicyError as exc:
                checked.append(
                    SourceCheckRow(index=index, status=SourceCheckStatus.INVALID, display=display, error=str(exc))
                )
                continue
            spec_hash = _hash_spec(item.spec)
            if spec_hash in first_row:
                status, error = SourceCheckStatus.DUPLICATE, f"Same as row {first_row[spec_hash] + 1}"
            else:
                status, error = SourceCheckStatus.NEW, ""
                first_row[spec_hash] = index
            checked.append(SourceCheckRow(index=index, status=status, display=display, error=error))
        return checked

    def remove_many(self, feed: Feed, ids: Iterable[str] | None) -> SourceRemoveResult:
        """Remove these sources from `feed`, or every one (`ids` None); their
        polling positions go with them, their items stay. Ids that aren't this
        feed's are ignored. A feed may end up with none."""
        self._assert_curated(feed)
        with source_set_locked(str(feed.id)):
            with transaction.atomic():
                removed = 0
                if ids is None:
                    removed = self._scoped(feed).count()
                    self._scoped(feed).delete()
                # Chunked: a batch can be past SQLite's bound-parameter limit. Each
                # id once, like resync.
                for chunk in batched(dict.fromkeys(ids or ()), ID_IN_CHUNK, strict=False):
                    deleted, _ = self._scoped(feed).filter(id__in=chunk).delete()
                    removed += deleted
                count = self._scoped(feed).count()
        return SourceRemoveResult(removed=removed, source_count=count)
