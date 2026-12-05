"""A source's identity and the row a new one is saved as: shared by the
whole-set replace (`set_sources`) and the batch add (`_sources_batch.py`), so
both identify and save a source the same way."""

from __future__ import annotations

import hashlib

import ulid

from feeds.models import Feed, Source
from feeds.policy import default_and_enforce_source_watermark
from openmagpie_schema.configs import SourceSpec, canonical_spec
from openmagpie_schema.feed import SourceInput


class ConcurrentSetSourcesError(Exception):
    """Another change to the same feed's source set (set, add, remove) holds its
    lock (`feed_set_lock`). The view layer maps it to 409; the caller retries."""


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
