"""Shared primitives for the LLM-backed action kinds (semantic_filter, extract):
the engine + model selection, the config base both kinds extend, and the
linked-article enrichment status their results carry.

Its own sibling module (not a concrete kind's), so neither kind imports its shared
base from the other -- the module-per-capability rule, mirroring `_delivery.py`.
Import these via the package `__init__`, not this module.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field

from .base import WatchActionConfigBase


class EngineSpec(BaseModel):
    """Which engine + model an LLM-backed action uses.

    A step runs on the account's LLM connection, on the API that connection
    speaks. `kind` doesn't pick it: a saved step keeps it as it was, and a
    save refuses one this server has no engine for (policy; the pure package
    can't know the registry). `model`, when non-empty, is the model the step
    runs with (else the connection's default model).
    """

    kind: str = ""
    model: str = ""


class EngineActionConfigBase(WatchActionConfigBase):
    """Shared config for the LLM-backed kinds (semantic_filter, extract): the
    engine + model selection and the opt-in linked-article fetch. Lets those
    actions share one prepare path (load config -> hydrate item -> resolve engine
    -> fetch external content) instead of duplicating it per kind."""

    # default = EngineSpec(): the account's LLM connection and its default model.
    engine: EngineSpec = Field(default_factory=EngineSpec)
    # Fetch the item's linked article and fold its readable text into the LLM call, so
    # the item is judged on the article's substance, not just its title/teaser. The
    # fetch target is per kind (the connector's SourcePayload.article_url): an HN link
    # post's off-site link, an RSS entry's own url. ON by default; set false to skip.
    # No-ops for a kind with no article to fetch (Reddit, Ask HN, HN comments).
    fetch_external_content: bool = True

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
