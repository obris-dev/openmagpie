"""Shared primitives for the LLM-backed action kinds (semantic_filter, extract):
the engine + model selection, the config base both kinds extend, and the
linked-article enrichment status their results carry.

Its own sibling module (not a concrete kind's), so neither kind imports its shared
base from the other -- the module-per-capability rule, mirroring `_delivery.py`.
Import these via the package `__init__`, not this module.
"""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from typing import ClassVar

from pydantic import BaseModel, Field

from openmagpie_schema.text import ID_MAX
from openmagpie_schema.watch_enums import ActionResourceKind

from .base import ActionResource, WatchActionConfigBase


class EngineSpec(BaseModel):
    """Which engine + model an LLM-backed action uses.

    `kind == ""` means "use the server default" ; the server fills it
    from settings and rejects an unregistered kind (policy ; the pure
    package can't know the registry). `model`, when non-empty, is the
    per-call model override the engine runs with (else the engine's
    server-side default).
    """

    kind: str = ""
    model: str = ""


class EngineActionConfigBase(WatchActionConfigBase):
    """Shared config for the LLM-backed kinds (semantic_filter, extract): the
    LLM connection it runs on, the engine + model selection and the opt-in
    linked-article fetch. Lets those actions share one prepare path (load
    config -> hydrate item -> resolve engine -> fetch external content)
    instead of duplicating it per kind."""

    # An older client drops `connection_id` (its model ignores the key): a
    # save that leaves out a saved one is refused rather than the step moved
    # to the default connection (`client_outdated`).
    KEPT_WHEN_SAVED: ClassVar[Mapping[str, str]] = {
        "connection_id": "`connection_id: null` to use the default connection"
    }

    # The account's LLM connection the step runs on (`/v1/connections`, an
    # LLM kind); null for the account's default one. `engine.model` is one
    # of its models, or empty for its default model.
    connection_id: str | None = Field(default=None, max_length=ID_MAX)

    # default = EngineSpec(kind=""); the server fills the real default kind from
    # settings + validates it (policy; the pure package can't know the registry).
    engine: EngineSpec = Field(default_factory=EngineSpec)
    # Fetch the item's linked article and fold its readable text into the LLM call, so
    # the item is judged on the article's substance, not just its title/teaser. The
    # fetch target is per kind (the connector's SourcePayload.article_url): an HN link
    # post's off-site link, an RSS entry's own url. ON by default; set false to skip.
    # No-ops for a kind with no article to fetch (Reddit, Ask HN, HN comments).
    fetch_external_content: bool = True

    def resource(self) -> ActionResource | None:
        """The LLM connection it's pinned to, if it is (the default one isn't
        recorded: it changes when the account picks another)."""
        return (
            None
            if self.connection_id is None
            else ActionResource(ActionResourceKind.LLM_CONNECTION, self.connection_id)
        )

    def engine_label(self) -> str:
        """The engine + model rendered for a config `summary()`: `engine(default)`
        for the empty 'use server default' kind, else `kind | model` (or
        `engine(kind)` when no model override). One place for the "default"
        placeholder, shared by every engine-backed kind's summary."""
        kind = self.engine.kind or "default"
        return f"{kind} | {self.engine.model}" if self.engine.model else f"engine({kind})"


# The result field both engine-backed kinds carry for linked-article enrichment
# provenance (`*Result.enrichment_status`). A by-name reader (the activity-get
# detail) imports this; a test pins it to both result models so a rename can't
# leave it stale. Lives here (with ExternalContentStatus) since the field is shared.
ENRICHMENT_STATUS_KEY = "enrichment_status"


class ExternalContentStatus(StrEnum):
    """How the linked-article enrichment fared for one run, recorded on the result
    so a finished run carries its own provenance: run WITH the article, or without
    it (none to fetch / disabled / the fetch yielded nothing). A run is never failed
    for missing enrichment ; this is the status of it."""

    NOT_APPLICABLE = "not_applicable"  # item had no article to fetch (Reddit, Ask HN, HN comments)
    DISABLED = "disabled"  # fetch_external_content was off
    INCLUDED = "included"  # fetched + extracted, folded into the LLM call
    # article WAS included + folded into the LLM call (like INCLUDED), but the direct
    # fetch was blocked and only the headless challenge-bypass sidecar could get it
    INCLUDED_VIA_FALLBACK = "included_via_fallback"
    UNAVAILABLE = "unavailable"  # the fetch FAILED (network / HTTP error, blocked host, timeout, oversize)
    MISSING = "missing"  # fetched OK, but no usable article text came out (paywall / JS-only / non-article)
