"""Replacing a feed's whole set of sources (`apply_set`), mixed into
`SourceService`: the diff and write under `set_sources`, which takes the
feed's source-set lock and a transaction around it. Split out so a caller
that also saves the feed's settings (`FeedService.update`) can run both in
ONE transaction under the lock, taken outside it."""

from __future__ import annotations

import builtins
import logging
from dataclasses import dataclass
from itertools import batched
from typing import TYPE_CHECKING

from django.db import transaction
from django.db.models import QuerySet
from django.utils import timezone
from pydantic import ValidationError as PydanticValidationError

from common.db import ID_IN_CHUNK
from feeds.configs import CuratedFeedConfig
from feeds.models import Feed, Source
from feeds.policy import PolicyError, SourceWatermarkError, seek_floor, validate_source_specs
from feeds.registry import load_config
from openmagpie_schema.feed import SourceInput, SourceSetResult

from ._source_rows import _hash_spec, new_source_row

logger = logging.getLogger("feeds")

# How many of the refused starts a refusal names (the first, as sent): enough
# for a line; its message counts the rest, like a step's refusal
# (`STEPS_NAMED_IN_REFUSAL`).
STARTS_NAMED_IN_REFUSAL = 5


@dataclass(frozen=True)
class SetPlan:
    """What replacing a feed's sources with a list would do (`plan_set`):
    the list deduped and keyed by spec hash (first occurrence wins, in the
    order given), the stored rows by their current hash, the ids of stored
    rows that repeat an earlier one, and the hashes added, removed and kept,
    the added ones in the order given."""

    new_by_hash: builtins.dict[str, SourceInput]
    stored: builtins.dict[str, builtins.dict]
    repeats: builtins.list[str]
    added: builtins.list[str]
    removed: builtins.list[str]
    persisted: builtins.list[str]

    def result(self) -> SourceSetResult:
        return SourceSetResult(
            added=len(self.added),
            removed=len(self.removed) + len(self.repeats),
            persisted=len(self.persisted),
            source_count=len(self.new_by_hash),
        )


class SourceSetMixin:
    """Mixed into `SourceService`, which provides `self.account_id` and the
    helpers stubbed under TYPE_CHECKING below (checker-only declarations; at
    runtime the MRO resolves them to the service's real methods)."""

    account_id: str

    if TYPE_CHECKING:

        def _scoped(self, feed: Feed) -> QuerySet[Source]: ...
        def _assert_curated(self, feed: Feed) -> None: ...

    def check_starts(self, feed: Feed, added: builtins.list[SourceInput]) -> None:
        """The start each source being ADDED chose (`last_event_at`), checked
        on one clock: never on a paused feed (resuming moves every source to
        now, so it would be lost), never in the future, and, once the feed has
        polled, no further back than it keeps items (`seek_floor`: an item
        pruned there would be recorded again as new). A feed that has never
        polled has recorded nothing, so nothing was pruned and any past start
        is fine. Every refused start is named, saying what to do, in one
        `SourceWatermarkError` (a `set` of an exported file meets these too: an
        edited row is a new source carrying its old mark),
        which the views key at `sources`. Run by `plan_set`, so by every save
        and preview that adds sources."""
        chosen = [item for item in added if item.last_event_at is not None]
        if not chosen:
            return
        self._assert_curated(feed)
        config = load_config(feed)
        if not isinstance(config, CuratedFeedConfig):  # narrowing: `_assert_curated` passed
            raise PolicyError(f"a start time needs a feed with a retention window (kind={feed.kind!r})")
        now = timezone.now()
        paused = not feed.is_active
        floor = seek_floor(retention_days=config.retention_days, now=now) if feed.last_polled_at else None
        kept = f"{config.retention_days} day{'' if config.retention_days == 1 else 's'}"
        problems: builtins.list[str] = []
        for item in chosen:
            start = item.last_event_at
            assert start is not None  # filtered above
            aware = start if start.tzinfo else start.replace(tzinfo=now.tzinfo)
            if paused:
                problems.append(
                    f"{item.spec.display()} can't take a start on a paused feed: "
                    "remove its last_event_at, or turn the feed on first."
                )
            elif aware > now:
                problems.append(f"{item.spec.display()} can't start in the future.")
            elif floor is not None and aware < floor:
                problems.append(
                    f"{item.spec.display()} can start at most {kept} back: "
                    "remove its last_event_at to start it from now."
                )
        if problems:
            shown = " ".join(problems[:STARTS_NAMED_IN_REFUSAL])
            more = len(problems) - STARTS_NAMED_IN_REFUSAL
            raise SourceWatermarkError(f"{shown} And {more} more." if more > 0 else shown)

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

    def plan_set(self, feed: Feed, items: builtins.list[SourceInput]) -> SetPlan:
        """The diff of `items` against the feed's stored sources, with what it
        adds checked (`validate_source_specs`, `check_starts`) in the order
        given. Writes nothing: `apply_set` writes it, and every preview (the
        `set_sources` and create dry runs) answers from it, so a preview can't
        skip a check the save runs. Only what the list adds is checked: a
        source already on the feed was checked when it was added, and checking
        it again would block every other edit (e.g. while a connector's token
        is unset)."""
        self._assert_curated(feed)
        new_by_hash = self._by_hash(feed, items)
        stored, repeats = self.stored_by_hash(feed)
        added = [h for h in new_by_hash if h not in stored]
        validate_source_specs([new_by_hash[h].spec for h in added])
        self.check_starts(feed, [new_by_hash[h] for h in added])
        return SetPlan(
            new_by_hash=new_by_hash,
            stored=stored,
            repeats=repeats,
            added=added,
            removed=[h for h in stored if h not in new_by_hash],
            persisted=[h for h in new_by_hash if h in stored],
        )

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
        plan = self.plan_set(feed, items)
        new_by_hash, stored, repeats = plan.new_by_hash, plan.stored, plan.repeats

        # Removed rows (and repeats) go first, then stale hashes are corrected,
        # then new rows go in: so the (account, feed, spec_hash) uniqueness
        # never sees two rows for one source.
        gone = [str(stored[h]["id"]) for h in plan.removed] + repeats
        for chunk in batched(gone, ID_IN_CHUNK, strict=False):
            self._scoped(feed).filter(id__in=chunk).delete()
        # One UPDATE per ID_IN_CHUNK rows, not one per row.
        healed = [Source(id=stored[h]["id"], spec_hash=h) for h in plan.persisted if stored[h]["spec_hash"] != h]
        Source.objects.bulk_update(healed, ["spec_hash"], batch_size=ID_IN_CHUNK)
        if plan.added:
            # `ignore_conflicts=True` is a belt against TTL expiry: the lock
            # auto-releases after `FEED_SET_LOCK_TIMEOUT_SECONDS` (60s), so a
            # pathological bulk apply over the timeout could let a second
            # writer in mid-flight and the two inserts could collide on
            # `(account_id, feed_id, spec_hash)`. Under the lock + post-lock
            # snapshot the row sets are normally disjoint by construction, so
            # the ignore is a no-op on the happy path.
            Source.objects.bulk_create(
                [new_source_row(self.account_id, feed, h, new_by_hash[h]) for h in plan.added],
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
            for h in plan.persisted
            if ((stored[h]["meta"] or {}), (stored[h]["field_map"] or {}))
            != (new_by_hash[h].meta, new_by_hash[h].field_map)
        ]
        Source.objects.bulk_update(refreshed, ["meta", "field_map"], batch_size=ID_IN_CHUNK)

        return plan.result()
