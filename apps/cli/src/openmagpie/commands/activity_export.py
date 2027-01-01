"""`magpie activity export`: export one action's runs (with their feed items) to a
file, for hand-off to another tool. The export sibling of `activity` summary /
list / get (the pattern a future `delivery export` would follow).

A read-only projection over the SAME activity data `magpie activity list` shows,
but shaped for export: it drains the whole matched window (not one page), writes
a file, defaults to CSV, and expands each run's `result` blob into columns -- so
pointing it at an `extract` action yields the hydrated `extracted.*` fields as
columns, and a `semantic_filter` action yields `score` / `reason`. Two independent
time windows filter the rows: `--occurred-*` on the item's source time,
`--completed-*` on when the run finished. Each window flag takes a relative
duration (`7d`, `24h`) or an absolute ISO datetime.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any, get_args, get_origin

import typer
from pydantic import ValidationError

from openmagpie_schema.watch import WatchActionWire, action_kind
from openmagpie_schema.watch_actions import WatchActionConfigBase
from openmagpie_schema.watch_enums import WatchActionRunState, choices

from .. import console
from ..context import app_ctx
from ._shared import (
    _DEFAULT_WINDOW,
    WINDOW_DAY_HINT,
    WINDOW_VALUE_GRAMMAR,
    _build_windows,
    _check_choice,
    _Col,
    _columns_option,
    _emit_columns_items,
    _emit_columns_stream,
    _handle_api_errors,
    _jsonl_rows_option,
    _print_columns_option,
    col,
)
from ._shared.columns.extract import _render_leaf
from .activity import _run_record, activity_app

# Rows requested per page: chosen to match the server's pagination cap (MAX_LIMIT in
# apps/core/common/api_params.py) so the drain fetches full pages. NOT an enforced
# shared constant -- it's just a request size, and paging is cursor-driven, so if the
# server caps lower it returns fewer + a cursor and the loop continues (no correctness
# risk). _MAX_PAGES bounds the drain so a runaway feed can't spin forever; if hit, we
# warn rather than silently truncate.
_PAGE_LIMIT = 1000
_MAX_PAGES = 500

# The fixed report columns; the run's `result.*` keys expand in between (see
# _result_columns). COMPLETED is the raw ISO string (not local-formatted like the
# activity table) so the export stays machine-parseable.
_LEADING_COLUMNS = [
    col("TITLE:feed_item.title", width=60),
    col("URL:feed_item.url"),
    col("EXTERNAL_URL:feed_item.external_url"),
    # The item's source time -- the `--occurred-*` filter axis, so a filtered export
    # can be sorted / verified by it. Raw ISO (like COMPLETED), kept machine-parseable.
    col("OCCURRED:feed_item.occurred_at"),
]
_TRAILING_COLUMNS = [col("STATE:run.state"), col("COMPLETED:run.completed_at")]


def _result_columns(records: list[dict]) -> list[_Col]:
    """Expand the union of each run's `result` keys (across all rows) into columns,
    since the dot-path projector has no glob. A scalar value becomes one column; a
    NESTED dict expands one level (`result.<key>.<subkey>`), so any dict-shaped
    result yields a column per sub-field. Generic on purpose: the page-union path
    serves a plugin's or an unknown kind, so it special-cases no kind's result shape. Order is
    stable: first-seen across the rows, scalar keys before nested ones."""
    scalar: list[str] = []  # result.<key>
    nested: list[str] = []  # result.<key>.<subkey>, stored as "<key>.<subkey>"
    for record in records:
        result = (record.get("run") or {}).get("result") or {}
        for key, value in result.items():
            if isinstance(value, dict):
                for sub in value:
                    if (path := f"{key}.{sub}") not in nested:
                        nested.append(path)
            elif key not in scalar:
                scalar.append(key)
    return [col(f"{k.upper()}:run.result.{k}") for k in scalar] + [
        col(f"{p.rsplit('.', 1)[-1].upper()}:run.result.{p}") for p in nested
    ]


def _page_union_columns(records: list[dict]) -> list[_Col]:
    """Columns from the union of result keys seen in `records` (used for a plugin's
    or an unknown kind, whose result shape this CLI doesn't know up front)."""
    return [*_LEADING_COLUMNS, *_result_columns(records), *_TRAILING_COLUMNS]


def _output_field_columns(action: WatchActionWire, config_class: type[WatchActionConfigBase]) -> list[_Col]:
    """A column per output field the step declares (`output_fields`, an
    Extract's `fields`), each reading its value off the run's result with the
    kind's `output_values`, once per row (its columns share the read), each
    value rendered as any cell is (`""`, a field it found nothing for, is
    `-`). A result the kind can't read gives `-` in each, not a broken file. A
    config that degraded to None (unreadable) declares none."""
    config = action.config
    names = [name for name in config.output_fields() if name] if isinstance(config, WatchActionConfigBase) else []
    last: dict[str, Any] = {"result": None, "values": {}}

    def values_of(result: dict[str, Any]) -> dict[str, Any]:
        if last["result"] is not result:
            try:
                values = config_class.output_values(result)
            except ValidationError:
                values = {}
            last.update(result=result, values=values)
        return last["values"]

    def value_of(name: str) -> Callable[[Any], str]:
        def read(result: Any) -> str:
            return _render_leaf(values_of(result).get(name) if isinstance(result, dict) else None)

        return read

    # Header uppercased (COMPANY), matching the fixed + page-union columns (STATE, SCORE).
    return [col(f"{name.upper()}:run.result", fmt=value_of(name)) for name in names]


def _is_map(annotation: Any) -> bool:
    """Whether a result field holds a map (`dict[...]`, also with `| None`)."""
    return get_origin(annotation) is dict or any(get_origin(arg) is dict for arg in get_args(annotation))


def _default_columns_for_action(action: WatchActionWire) -> Callable[[list[dict]], list[_Col]]:
    """A resolver `(page-1 records) -> default columns` for an action (a user
    `--columns` overrides these downstream). Always a resolver, so callers never
    branch on the shape; per kind it reaches to the right SOURCE:

      - a built-in kind (its entry in `ACTION_KINDS`): a column per output field
        the step declares (an Extract's `fields`), then its Result model's other
        fields (an Extract's status and enrichment, a webhook's HTTP status), so
        a CSV can tell a full extraction from an empty one. A field holding a
        map (an Extract's `extracted`, the output fields' values) is no column:
        its values are the output fields' columns.
      - a plugin's or unknown kind: the page-union resolver (the result keys seen
        on the first page).

    A built-in's columns are DETERMINISTIC: its resolver ignores the page, so the
    CSV header never depends on which runs land on page 1. The export dedupes any
    header clash with the fixed columns."""
    spec = action_kind(action.kind)
    if spec is None:
        return _page_union_columns  # unknown shape: the resolver inspects page 1
    gives = spec.config.has_output_fields()
    outputs = _output_field_columns(action, spec.config) if gives else []
    if gives and not outputs:
        # A corrupt at-rest config degrades to null (config=None), so it has no
        # readable output fields; we'd silently export only the fixed columns, so flag it.
        console.warn(
            "This step declares no readable output fields (its config may be unreadable); exporting fixed columns only."
        )
    # A kind with output fields keeps their values in a map on its result (an
    # Extract's `extracted`): they're the columns above, so the map isn't one.
    fixed_result = [
        col(f"{name.upper()}:run.result.{name}")
        for name, field in spec.result.model_fields.items()
        if not (gives and _is_map(field.annotation))
    ]
    result_cols = [*outputs, *fixed_result]
    fixed = [*_LEADING_COLUMNS, *result_cols, *_TRAILING_COLUMNS]
    return lambda _page: fixed  # deterministic: same columns regardless of the page


def _iter_records(action_id: str, *, state: str | None, windows: dict[str, str]) -> Iterator[list[dict]]:
    """Yield each page's joined run records ({run, feed_item, feed, action}),
    draining the matched window PAGE BY PAGE so a caller streams without holding
    it all. Bounded by _MAX_PAGES so a runaway never spins; a hit warns (no silent
    cut)."""
    api = app_ctx().api.activity
    cursor: str | None = None
    for _ in range(_MAX_PAGES):
        resp = api.list(action_id, state=state, after=cursor, limit=_PAGE_LIMIT, **windows)
        yield [_run_record(run, resp) for run in resp.items]
        cursor = resp.next_cursor
        if not cursor:
            return
    console.warn(f"Stopped at {_MAX_PAGES * _PAGE_LIMIT} rows; narrow the window to capture the rest.")


@activity_app.command("export")
@_handle_api_errors
def export(
    action_id: str = typer.Option(
        ..., "--action", "-a", help="Action id whose runs to export (e.g. an extract action)."
    ),
    occurred_since: str | None = typer.Option(
        None,
        "--occurred-since",
        help=f"Lower bound on the item's source time: {WINDOW_VALUE_GRAMMAR}. {WINDOW_DAY_HINT}.",
    ),
    occurred_until: str | None = typer.Option(
        None, "--occurred-until", help="Upper bound on the item's source time (same grammar as --occurred-since)."
    ),
    completed_since: str | None = typer.Option(
        None,
        "--completed-since",
        help=f"Lower bound on when the run completed: {WINDOW_VALUE_GRAMMAR}. {WINDOW_DAY_HINT}.",
    ),
    completed_until: str | None = typer.Option(
        None, "--completed-until", help="Upper bound on when the run completed (same grammar as --completed-since)."
    ),
    state: str | None = typer.Option(
        None, "--state", "-s", help=f"Filter by run state ({choices(WatchActionRunState)})."
    ),
    jsonl: bool = _jsonl_rows_option("run"),
    columns: str | None = _columns_option("feed_item.title,feed_item.url,run.result"),
    print_columns: bool = _print_columns_option("run"),
    output: str | None = typer.Option(
        None, "--output", "-o", help="File to write the export to (required, unless --print-columns)."
    ),
) -> None:
    """Export an action's runs (joined to their feed items) to a FILE.

    Writes `-o <file>` (required), as CSV (default) or NDJSON with `--jsonl`. An
    export is a file, not terminal output: browse runs interactively with `magpie
    activity list` instead. Each run's `result` fields become columns, so an
    extract action's hydrated fields export directly. With no window flag it
    defaults to the last 7 days (by completion), not the whole retention window.
    Use `--print-columns` to list the available column dot-paths."""
    # The export needs a destination; check first so `magpie activity export -a X` errors on
    # the missing -o straight away (before the window-default warning or any fetch).
    if not output and not print_columns:
        raise typer.BadParameter("export writes a file: pass -o <path> (or --print-columns to list the columns).")
    _check_choice(state, WatchActionRunState)  # reject a typo'd state client-side (like activity list)
    windows, defaulted = _build_windows(
        occurred_since=occurred_since,
        occurred_until=occurred_until,
        completed_since=completed_since,
        completed_until=completed_until,
    )
    if defaulted:
        console.warn(
            f"No time window given; defaulting to runs completed in the last {_DEFAULT_WINDOW}. "
            f"Pass --completed-since / --occurred-since ({WINDOW_VALUE_GRAMMAR}) to widen or shift it."
        )

    # --print-columns: sample one page to list the available dot-paths, then exit
    # (a small terminal-friendly listing; no file needed). No get_action / column
    # resolution here -- it lists the sample record's raw paths, not the columns.
    if print_columns:
        first_page = next(_iter_records(action_id, state=state, windows=windows), [])
        _emit_columns_items(
            items=first_page,
            record_of=lambda record: record,
            default_columns=[],  # --print-columns lists the sample record's dot-paths; columns unused
            columns=columns,
            transpose=False,
            print_columns=True,
            jsonl=jsonl,  # forward it so --print-columns --jsonl raises the contradiction (not silently ignored)
            output=output,
            empty_msg="No runs match.",
        )
        return

    # Resolve columns from the action itself (extract -> its declared fields), so
    # they don't hinge on what lands on page 1. Also validates the action exists.
    default_columns = _default_columns_for_action(app_ctx().api.watch.get_action(action_id))

    # The export itself is a file (an open-in-a-spreadsheet artifact, not a 2k-line
    # terminal dump), streamed page-by-page so memory stays bounded. (`-o` presence
    # is guaranteed by the up-front check.)
    written = _emit_columns_stream(
        pages=_iter_records(action_id, state=state, windows=windows),
        record_of=lambda record: record,
        default_columns=default_columns,
        columns=columns,
        jsonl=jsonl,
        output=output,
    )
    console.success(f"Wrote {written} run(s) to {output}")
