"""Rendering for `magpie openbower signal` reads: the `list` columns and the
detail field-table (as `webhook`'s). The webhook URL comes masked from the
server."""

from __future__ import annotations

from typing import Any

from ... import console
from ...api.openbower import OpenBowerSignalMutationResponse, OpenBowerSignalWire
from .._shared import _print_detail, col
from .._shared.signal_columns import column_label


def _labels(columns: Any) -> str:
    """The `columns` cell: each column's label, in OpenBower's order."""
    labels = [str(column.get("label", "")) for column in columns or [] if isinstance(column, dict)]
    return ", ".join(labels) or console.EMPTY


# Default `signal list` columns: what it's called, OpenBower's id for it, its columns.
_SIGNAL_COLUMNS = [
    col("ID:id"),
    col("NAME:name"),
    col("OPENBOWER ID:external_id"),
    col("COLUMNS:columns", fmt=_labels),
]


def _print_signal(signal: OpenBowerSignalWire | OpenBowerSignalMutationResponse, title: str) -> None:
    """A saved signal as a FIELD | VALUE table, like every other detail view;
    its columns in one row, each with its key (what a step's `columns` map
    names) and type: "Company [c_company] (text)". A create's preview has no
    keys yet (OpenBower makes them)."""
    column_line = ", ".join(column_label(column.label, column.key, column.type) for column in signal.columns)
    # A create's preview has no id or URL yet (nothing is made in OpenBower):
    # those rows are left out, so it shows only what's about to be made.
    made = [("external_id", signal.external_id), ("webhook_url", signal.webhook_url)]
    rows: list[tuple[str, str]] = [
        ("name", signal.name),
        *[(field, value) for field, value in made if value is not None],
        ("columns", column_line or console.EMPTY),
    ]
    # The detail view's VALUE is uncapped (`_print_detail`): every column's
    # key shows in full, however many columns the signal has.
    _print_detail(title, rows)
