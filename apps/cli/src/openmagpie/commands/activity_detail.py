"""`magpie activity get`'s detail: one run in full. The per-kind fields a
run's result carries (a filter's score, bar and model; extract's values), then
the post, its feed and step, the timing, and for a delivery step where its
latest attempt went and what it sent. Split from `activity.py` (the noun's
commands) to keep each module under the length cap."""

from __future__ import annotations

from openmagpie_schema.watch import WatchActionRunView, WatchActionRunWire
from openmagpie_schema.watch_actions import ExternalContentStatus, ExtractResult, SemanticFilterResult
from openmagpie_schema.watch_enums import WatchActionDeliveryState, WatchActionKind

from .. import console
from ._shared import _as_enum, _fmt_score, _print_detail


def _score(run: WatchActionRunWire) -> str:
    """The semantic-filter score from the typed result, 2dp ; '-' for kinds that
    don't score (`run.result` is not a SemanticFilterResult) or runs that never
    produced one (`run.result` is None)."""
    result = run.result
    score = result.score if isinstance(result, SemanticFilterResult) else None
    return _fmt_score(score)


# ── Per-kind run rendering ──────────────────────────────────────────────────
#
# A run's `result` is a per-kind blob (SemanticFilterResult, ExtractResult,
# WebhookResult, BowerResult, LogResult), so the fields worth surfacing on the
# `get` detail are kind-specific. Each kind gets a RunFormatter contributing
# its fields ; the base contributes none, so an unmapped / unknown kind still
# renders the common skeleton. A registry, not an if/elif chain, so a new kind
# is one entry. Mirrors the server's per-kind typed-blob registry.


class RunFormatter:
    """Base: no kind-specific DETAIL fields (the `get` view). The list view is a
    dot-path projection of the run record, so it needs no per-kind columns."""

    def detail_fields(self, run: WatchActionRunWire) -> list[tuple[str, str]]:
        return []


class FilterRunFormatter(RunFormatter):
    """`semantic_filter`: relevance score + reason + enrichment on the `get` detail."""

    def detail_fields(self, run: WatchActionRunWire) -> list[tuple[str, str]]:
        result = run.result
        # Score is emitted unconditionally ('-' when absent, via _score) so the
        # detail agrees with the list SCORE column even for a pending / errored run;
        # reason + enrichment need the typed result and are gated on it.
        fields = [("score", _score(run))]
        if not isinstance(result, SemanticFilterResult):
            return fields
        # The bar this run was judged by (recorded on the run, so it holds after
        # the step's threshold changes; older runs have none).
        if result.threshold is not None:
            fields.append(("passes at", f"{result.threshold:.2f}"))
        if result.model:
            fields.append(("engine model", result.model))
        if result.reason:
            fields.append(("reason", result.reason))
        # Linked-article enrichment provenance, shown only when there's something
        # to say: NOT_APPLICABLE (no off-site link) is omitted, so a title-only
        # score is explained (included / unavailable / missing / disabled).
        if result.enrichment_status != ExternalContentStatus.NOT_APPLICABLE:
            fields.append(("enrichment", str(result.enrichment_status)))
        return fields


class ExtractRunFormatter(RunFormatter):
    """`extract`: the hydrated fields + completeness `status` + enrichment on the
    `get` detail (so the interactive view surfaces the same blob the export does,
    not a state-only row)."""

    def detail_fields(self, run: WatchActionRunWire) -> list[tuple[str, str]]:
        result = run.result
        # A pending / errored run (result is None) or a non-extract row: no fields.
        if not isinstance(result, ExtractResult):
            return []
        # Every field it looked for; one it couldn't fill is stored as "", and
        # reads as the one absent marker, as `list` and the export show it.
        fields = [(name, value if value.strip() else console.EMPTY) for name, value in result.extracted.items()]
        # ExtractStatus is a StrEnum (always set + truthy), so status always shows.
        fields.append(("status", str(result.status)))
        if result.model:
            fields.append(("engine model", result.model))
        # Enrichment provenance, shown only when meaningful (NOT_APPLICABLE
        # omitted), mirroring FilterRunFormatter.
        if result.enrichment_status != ExternalContentStatus.NOT_APPLICABLE:
            fields.append(("enrichment", str(result.enrichment_status)))
        return fields


_RUN_FORMATTERS: dict[WatchActionKind, RunFormatter] = {
    WatchActionKind.SEMANTIC_FILTER: FilterRunFormatter(),
    WatchActionKind.EXTRACT: ExtractRunFormatter(),
}
_BASE_RUN_FORMATTER = RunFormatter()


def _run_formatter(run_kind: WatchActionKind | str) -> RunFormatter:
    """The formatter for the RUN's OWN kind (denormalized on the wire), so it's
    right even for an orphan (deleted-action) run or one whose action's kind was
    edited after it ran. Base formatter when the kind is unknown to this build."""
    kind = _as_enum(run_kind, WatchActionKind)
    if kind is None:
        return _BASE_RUN_FORMATTER
    return _RUN_FORMATTERS.get(kind, _BASE_RUN_FORMATTER)


def _print_activity_detail(view: WatchActionRunView) -> None:
    run = view.run
    # state, then the kind-specific fields (e.g. filter score + reason), then the
    # common item / feed / action / timing skeleton.
    fields: list[tuple[str, str]] = [("state", str(run.state)), *_run_formatter(run.kind).detail_fields(run)]
    # Honest item fields: each shown only when the connector populated it (no
    # substituting one for another). The item id always identifies the row, even
    # when the item itself was pruned by retention.
    if view.feed_item is not None:
        item = view.feed_item
        if item.title:
            fields.append(("title", item.title))
        if item.url:
            fields.append(("url", item.url))
        if item.source_label:
            fields.append(("source", item.source_label))
    fields.append(("item id", run.feed_item_id))
    if view.feed is not None:
        fields.append(("feed", view.feed.name))
    if view.action is not None:
        fields.append(("action", f"{view.action.kind} (rank {view.action.rank})"))
    fields.append(("scheduled", console.timestamp(run.scheduled_at)))
    fields.append(("completed", console.timestamp(run.completed_at)))
    if run.error:
        fields.append(("error", run.error))
    fields.extend(_delivery_lines(view))
    _print_detail(f"activity {run.id}", fields)


# How an attempt reads by its state: where it went, and the prefix on what it
# carried. Every state is mapped (a new one is a KeyError, not a silent
# "tried"), the same words as the run drawer.
_ATTEMPT_WORDS: dict[WatchActionDeliveryState, tuple[str, str]] = {
    WatchActionDeliveryState.SUCCEEDED: ("delivered to", "delivered"),
    WatchActionDeliveryState.FAILED: ("tried", "tried"),
    WatchActionDeliveryState.ERRORED: ("tried", "tried"),
    WatchActionDeliveryState.PENDING: ("sending to", "sending"),
}


def _delivery_lines(view: WatchActionRunView) -> list[tuple[str, str]]:
    """A delivery step's latest attempt (where it went, as hit; "tried" when it
    failed) and what it delivered for this post, one line per field ("delivered: url"),
    as the run drawer shows them. Nothing for a run that hasn't delivered."""
    delivery = view.delivery
    if delivery is None:
        return []
    went, carried = _ATTEMPT_WORDS[delivery.state]
    lines: list[tuple[str, str]] = []
    if delivery.target_host:
        lines.append((went, f"{delivery.method} {delivery.target_host}"))
    # The answer it got (none when the call never returned: a timeout, a
    # refused connection; the run's error says why).
    if delivery.http_status is not None:
        lines.append(("result", f"HTTP {delivery.http_status}"))
    if delivery.item_count > 1:
        lines.append(("batch", f"{delivery.item_count} posts"))
    for name, value in (delivery.item or {}).items():
        lines.append((f"{carried}: {name}", _one_line(value)))
    return lines


def _one_line(value: str | None) -> str:
    """A sent value on one line of the `get` table: a post's body can carry
    newlines, which the table prints as-is and so spill out of the VALUE
    column; folded to single spaces. Nothing sent is the one absent marker."""
    if value is None:
        return console.EMPTY
    return " ".join(value.split())
