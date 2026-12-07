"""A source's identity, the row a new one is saved as, and the lock every
change to a feed's source set holds: shared by the whole-set replace
(`set_sources`), the bulk remove (`_sources_batch.py`) and feed delete, so
they identify, save and lock the same way."""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from contextlib import contextmanager

import ulid

from common.locks import feed_set_lock
from feeds.models import Feed, Source
from feeds.policy import default_and_enforce_source_watermark
from openmagpie_schema.configs import SourceSpec, canonical_spec
from openmagpie_schema.feed import SourceInput


class ConcurrentSetSourcesError(Exception):
    """Another change to the same feed's source set (set, remove, delete) holds
    its lock (`feed_set_lock`). The view layer maps it to 409; the caller
    retries."""

    def __init__(self, feed_id: str) -> None:
        super().__init__(f"another source change is in progress for feed {feed_id}; retry in a moment")
        self.feed_id = feed_id


@contextmanager
def source_set_locked(feed_id: str) -> Iterator[None]:
    """Hold this feed's source-set lock for the block, or raise
    `ConcurrentSetSourcesError` (409) while another change holds it. Take it
    outside the transaction (see `common.locks`)."""
    with feed_set_lock(feed_id) as acquired:
        if not acquired:
            raise ConcurrentSetSourcesError(feed_id)
        yield


def _hash_spec(spec: SourceSpec) -> str:
    """sha256 of the spec's canonical identity.

    Routes through `openmagpie_schema.configs.canonical_spec` - the ONE definition of a
    source's identity, shared with the magpie CLI's source-diff - so the hash and
    the CLI's comparison can't drift. That canonicalizer uses sorted-key JSON over
    `model_dump`, NOT declaration-order `model_dump_json`, so a field reorder /
    alias on a SourceSpec subclass can't silently change every hash and break
    dedup. Pinned by a regression test in `feeds/tests.py::SpecHashCanonicalTests`."""
    return hashlib.sha256(canonical_spec(spec).encode("utf-8")).hexdigest()


def new_source_row(account_id: str, feed: Feed, spec_hash: str, item: SourceInput) -> Source:
    """The unsaved row for a source being added. Its watermark starts at the
    input's `last_event_at`, or now (the policy refuses a future one)."""
    return Source(
        id=str(ulid.ulid()),
        account_id=account_id,
        feed_id=str(feed.id),
        kind=item.spec.kind,
        spec=item.spec.model_dump(mode="json"),
        spec_hash=spec_hash,
        last_event_at=default_and_enforce_source_watermark(item.last_event_at),
        meta=item.meta,
        field_map=item.field_map,
    )
