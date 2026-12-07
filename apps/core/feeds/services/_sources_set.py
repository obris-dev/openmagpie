"""Replacing a feed's whole set of sources (`apply_set`), mixed into
`SourceService`: the diff and write under `set_sources`, which takes the
feed's source-set lock and a transaction around it. Split out so a caller
that also saves the feed's settings (`FeedService.update`) can run both in
ONE transaction under the lock, taken outside it."""

from __future__ import annotations

import builtins
import logging
from itertools import batched
from typing import TYPE_CHECKING

from django.db import transaction
from django.db.models import QuerySet
from pydantic import ValidationError as PydanticValidationError

from common.db import ID_IN_CHUNK
from feeds.models import Feed, Source
from feeds.policy import validate_source_specs
from openmagpie_schema.feed import SourceInput, SourceSetResult

from ._source_rows import _hash_spec, new_source_row

logger = logging.getLogger("feeds")


class SourceSetMixin:
    """Mixed into `SourceService`, which provides `self.account_id` and the
    helpers stubbed under TYPE_CHECKING below (checker-only declarations; at
    runtime the MRO resolves them to the service's real methods)."""

    account_id: str

    if TYPE_CHECKING:

        def _scoped(self, feed: Feed) -> QuerySet[Source]: ...
        def _assert_curated(self, feed: Feed) -> None: ...

    def _by_hash(self, feed: Feed, items: builtins.list[SourceInput]) -> dict[str, SourceInput]:
        """`items` keyed by spec hash, first occurrence winning (later
        duplicates logged)."""
        new_by_hash: dict[str, SourceInput] = {}
        for item in items:
            h = _hash_spec(item.spec)
            if h in new_by_hash:
                # Silent first-wins would mask scraper bugs (e.g. two
                # entries of the same URL with different `meta` tags).
                # Surface it.
                logger.warning(
                    "set_sources: duplicate input spec %r on feed %s ; keeping first occurrence, dropping later (meta=%r, field_map=%r)",
                    item.spec.display(),
                    feed.id,
                    item.meta,
                    item.field_map,
                )
                continue
            new_by_hash[h] = item
        return new_by_hash

    def stored_by_hash(self, feed: Feed) -> tuple[builtins.dict[str, builtins.dict], builtins.list[str]]:
        """The feed's stored sources keyed by their CURRENT hash (recomputed
        from each stored spec, the way an incoming source is hashed), plus the
        ids of rows that now repeat an earlier one. The stored `spec_hash`
        column can be stale (a spec model gained a defaulted field, or a
        normalization changed); trusting it would read every such source as
        removed and re-added, resetting its polling position. A spec that no
        longer validates keeps its stored hash."""
        stored: builtins.dict[str, builtins.dict] = {}
        repeats: builtins.list[str] = []
        rows = self._scoped(feed).order_by("id").values("id", "spec", "spec_hash", "meta", "field_map")
        for row in rows:
            try:
                current = _hash_spec(SourceInput.model_validate({"spec": row["spec"]}).spec)
            except PydanticValidationError:
                current = row["spec_hash"]
            if current in stored:
                repeats.append(str(row["id"]))
                continue
            stored[current] = row
        return stored, repeats

    def apply_set(self, feed: Feed, items: builtins.list[SourceInput]) -> SourceSetResult:
        """The replace itself (see `set_sources`), for a caller that already
        holds `source_set_locked(feed)` and has a transaction open inside it:
        `set_sources`, or `FeedService.update`, which saves the feed's settings
        in the same transaction. Taking the lock here instead would release it
        before that outer transaction commits. Stored rows are matched by
        their current hash (`stored_by_hash`) and changed by id; a stale
        stored hash is corrected."""
        self._assert_curated(feed)
        if not transaction.get_connection().in_atomic_block:
            raise RuntimeError("apply_set runs inside the caller's transaction (under source_set_locked)")
        new_by_hash = self._by_hash(feed, items)
        new_hashes = set(new_by_hash)
        stored, repeats = self.stored_by_hash(feed)
        existing_hashes = set(stored)

        added_hashes = new_hashes - existing_hashes
        removed_hashes = existing_hashes - new_hashes
        persisted_hashes = existing_hashes & new_hashes
        # Only what this set adds: a source already on the feed was
        # validated when it was added, and re-checking it would block every
        # other edit (e.g. while a connector's token is unset).
        validate_source_specs([new_by_hash[h].spec for h in added_hashes])

        # Removed rows (and repeats) go first, then stale hashes are corrected,
        # then new rows go in: so the (account, feed, spec_hash) uniqueness
        # never sees two rows for one source.
        gone = [str(stored[h]["id"]) for h in removed_hashes] + repeats
        for chunk in batched(gone, ID_IN_CHUNK, strict=False):
            self._scoped(feed).filter(id__in=chunk).delete()
        # One UPDATE per ID_IN_CHUNK rows, not one per row.
        healed = [Source(id=stored[h]["id"], spec_hash=h) for h in persisted_hashes if stored[h]["spec_hash"] != h]
        Source.objects.bulk_update(healed, ["spec_hash"], batch_size=ID_IN_CHUNK)
        if added_hashes:
            # `ignore_conflicts=True` is a belt against TTL expiry: the lock
            # auto-releases after `FEED_SET_LOCK_TIMEOUT_SECONDS` (60s), so a
            # pathological bulk apply over the timeout could let a second
            # writer in mid-flight and the two inserts could collide on
            # `(account_id, feed_id, spec_hash)`. Under the lock + post-lock
            # snapshot the row sets are normally disjoint by construction, so
            # the ignore is a no-op on the happy path.
            Source.objects.bulk_create(
                [new_source_row(self.account_id, feed, h, new_by_hash[h]) for h in added_hashes],
                ignore_conflicts=True,
            )
        # Persisted rows: refresh meta + field_map ONLY where the input
        # actually changed them (a 1000-source no-op re-import is zero
        # UPDATEs). Watermarks (last_event_at) are never touched here. This
        # change surface (spec via spec_hash + meta + field_map, NOT the
        # watermark) is captured by `openmagpie_schema.configs.source_identity`,
        # which the magpie CLI's `feed edit` warning diffs on - keep this
        # reconcile in sync with that definition.
        refreshed = [
            Source(id=stored[h]["id"], meta=new_by_hash[h].meta, field_map=new_by_hash[h].field_map)
            for h in persisted_hashes
            if ((stored[h]["meta"] or {}), (stored[h]["field_map"] or {}))
            != (new_by_hash[h].meta, new_by_hash[h].field_map)
        ]
        Source.objects.bulk_update(refreshed, ["meta", "field_map"], batch_size=ID_IN_CHUNK)

        return SourceSetResult(
            added=len(added_hashes),
            removed=len(removed_hashes) + len(repeats),
            persisted=len(persisted_hashes),
            source_count=len(new_hashes),
        )
