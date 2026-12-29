"""The semantic_filter kind: LLM relevance gate config + result."""

from __future__ import annotations

from typing import Annotated, Any, ClassVar

from pydantic import BaseModel, Field

from openmagpie_schema.watch_enums import WatchActionKind

from ._engine import EngineActionConfigBase, ExternalContentStatus
from .base import WatchActionConfigBase, WatchActionConfigSummary

# A value on the relevance score's scale, 0 to 1: the score itself, and any
# bar a run was ever judged by. A run's record is checked by this base rule
# only, so it reads back whatever the step allowed when it ran.
ScoreScale = Annotated[float, Field(ge=0.0, le=1.0)]

# The bar a step may be set to now: above 0 and at most 1 (a 0 bar would pass
# everything; an engine that scores "irrelevant" as 0 would never gate). It
# sits inside ScoreScale, so every bar a step accepts is one a run can record,
# and tightening it later leaves older runs readable (pinned by a test). Its
# bounds are declared on their own rather than stacked on ScoreScale: stacked,
# the JSON Schema carries both `minimum` and `exclusiveMinimum`, and the web's
# generated zod keeps only the `minimum`, so it would accept a 0 bar.
FilterThreshold = Annotated[float, Field(gt=0.0, le=1.0)]


class SemanticFilterConfig(EngineActionConfigBase):
    """Config for a WatchAction with kind == 'semantic_filter'.

    The LLM relevance gate: scores each item against `instructions` with
    `engine`, and the run GATES the chain when the score is below
    `threshold` (a pass=false). It is the v2 home for what the old
    Listener carried as instructions + engine + hit_threshold ; it owns
    no feed (the Watch subscribes to feeds) and no delivery (that's the
    delivery actions)."""

    CONFIG_KIND: ClassVar[str] = WatchActionKind.SEMANTIC_FILTER.value

    # What the engine scores items against (required ; an empty filter
    # would pass everything and defeat the purpose).
    instructions: str
    # The run passes (advances the chain) when score >= threshold, else
    # GATES. Bounded by FilterThreshold (above 0, at most 1).
    threshold: FilterThreshold = 0.8
    # engine, connection_id + fetch_external_content are inherited from EngineActionConfigBase.

    model_config = {"extra": "ignore"}

    def redacted_dump(self) -> dict[str, Any]:
        """No secrets in a semantic filter (instructions / engine /
        threshold are all non-secret), so a plain dump is safe. The
        contract is here so a future secret-bearing kind can't ship
        without implementing it."""
        return self.model_dump(mode="json")

    def summary(self) -> WatchActionConfigSummary:
        # engine_label() renders the "use server default" placeholder, so the preview
        # reads "engine(default) >= 0.80", not a bare ">= 0.80".
        return WatchActionConfigSummary(detail=f"{self.engine_label()} >= {self.threshold:.2f}")

    def merge_preserving(self, prior: WatchActionConfigBase) -> SemanticFilterConfig:
        """Nothing to carry forward: a semantic filter has no masked
        secrets or runtime state, so the submitted config wins wholesale."""
        return self


class SemanticFilterResult(BaseModel):
    """Result a semantic-filter run writes to WatchActionRun.result.

    `passed` is the gate decision (False -> the run is GATED, the chain
    stops) ; `score` is the engine's relevance in [0.0, 1.0] (kept for the
    audit log + threshold tuning), on the ScoreScale the engine contract and
    the threshold share, so an out-of-range score is rejected at the write
    boundary, not silently logged. `passed` not `pass`
    because `pass` is a Python keyword. `enrichment_status` records the STATUS of
    the linked-article fetch (provenance for the score) ; the article TEXT itself
    is never stored here, the fetch is lazy and ephemeral."""

    passed: bool
    score: ScoreScale
    reason: str = ""
    # STATUS of the linked-article enrichment, NOT the article text (never stored).
    # NOT_APPLICABLE is both "this item had no off-site link" AND the default for
    # results persisted before this field existed -- don't read it as proof there
    # was no link.
    enrichment_status: ExternalContentStatus = ExternalContentStatus.NOT_APPLICABLE
    # The bar this run was judged against (the step's threshold at the time),
    # so the run still reads true after the step's threshold changes. Checked
    # by the base ScoreScale, not the step's FilterThreshold, so a later
    # tightening of the setting never makes a stored run unreadable. None on
    # results written before it was recorded.
    threshold: ScoreScale | None = None
    # The model that judged this run, as the API answered (often an alias's
    # dated snapshot; the name asked for when a backend doesn't say), so a
    # switch shows on the runs it touched, ours or the provider's. None on
    # results written before it was recorded.
    model: str | None = None
