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

from pydantic import BaseModel, Field, field_validator

from openmagpie_schema.text import StoredStr
from openmagpie_schema.watch_enums import ActionResourceKind

from .base import RESOURCE_ID_MAX, ActionResource, WatchActionConfigBase


class EngineSpec(BaseModel):
    """Which engine + model an LLM-backed action uses.

    A step runs on its LLM connection (`connection_id`, else the account's
    default), on the API that connection speaks. `kind` doesn't pick it: a saved step keeps it as it was, and a
    save refuses one this server has no engine for (policy; the pure package
    can't know the registry). `model`, when non-empty, is the model the step
    runs with (else the connection's default model).
    """

    kind: str = ""
    model: str = ""


class EngineActionConfigBase(WatchActionConfigBase):
    """Shared config for the LLM-backed kinds (semantic_filter, extract): the
    LLM connection it runs on, the model and the opt-in linked-article fetch.
    Lets those actions share one prepare path (load config -> hydrate item ->
    resolve engine -> fetch external content) instead of duplicating it per
    kind."""

    # A client older than `connection_id` would drop it and move the step to
    # the default: its save is refused instead (`client_outdated`).
    KEPT_WHEN_SAVED: ClassVar[Mapping[str, str]] = {
        "connection_id": "`connection_id: null` to run on the account's default LLM"
    }

    connection_id: StoredStr | None = Field(
        default=None,
        description="The account's LLM connection the step runs on (`magpie llm list`); "
        "null for the account's default one, whichever that is when it runs.",
    )
    # default = EngineSpec(): the connection's default model.
    engine: EngineSpec = Field(default_factory=EngineSpec)
    # Fetch the item's linked article and fold its readable text into the LLM call, so
    # the item is judged on the article's substance, not just its title/teaser. The
    # fetch target is per kind (the connector's SourcePayload.article_url): an HN link
    # post's off-site link, an RSS entry's own url. ON by default; set false to skip.
    # No-ops for a kind with no article to fetch (Reddit, Ask HN, HN comments).
    fetch_external_content: bool = True

    @field_validator("connection_id", mode="after")
    @classmethod
    def _connection_id(cls, connection_id: str | None) -> str | None:
        if connection_id is not None and not 0 < len(connection_id) <= RESOURCE_ID_MAX:
            raise ValueError(
                "`connection_id` isn't an LLM connection's id: pick one of the account's, or null for the default"
            )
        return connection_id

    def resource(self) -> ActionResource | None:
        """The LLM connection it names, if it names one. A step on the default
        points at none: it moves with the default."""
        return (
            None
            if self.connection_id is None
            else ActionResource(ActionResourceKind.LLM_CONNECTION, self.connection_id)
        )

    def engine_label(self) -> str:
        """The engine + model rendered for a config `summary()`: `engine(default)`
        for the empty 'use server default' kind, else `kind | model` (or
        `engine(kind)` when no model override), then ` on <connection_id>`
        for a step that names its connection. One place for the "default"
        placeholder, shared by every engine-backed kind's summary."""
        kind = self.engine.kind or "default"
        label = f"{kind} | {self.engine.model}" if self.engine.model else f"engine({kind})"
        return label if self.connection_id is None else f"{label} on {self.connection_id}"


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
