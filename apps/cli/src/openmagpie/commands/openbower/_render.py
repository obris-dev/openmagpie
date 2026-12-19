"""Rendering for `magpie openbower signal` reads: the `list` columns and the
detail field-table (as `webhook`'s). The webhook URL comes masked from the
server."""

from __future__ import annotations

from typing import Any

from ... import console
from ...api.openbower import OpenBowerSignalMutationResponse, OpenBowerSignalWire
from .._shared import col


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
    its columns in one row, each with its type (as `webhook`'s headers)."""
    console.header(title)
    column_line = ", ".join(f"{column.label} ({column.type})" for column in signal.columns)
    # A create's preview has no id or URL yet (nothing is made in OpenBower):
    # those rows are left out, so it shows only what's about to be made.
    made = [("external_id", signal.external_id), ("webhook_url", signal.webhook_url)]
    rows: list[tuple[str, str]] = [
        ("name", signal.name),
        *[(field, value) for field, value in made if value is not None],
        ("columns", column_line or console.EMPTY),
    ]
    columns: list[console.Column[tuple[str, str]]] = [
        console.Column("FIELD", lambda kv: kv[0], width=16),
        console.Column("VALUE", lambda kv: kv[1], width=64),
    ]
    console.table(rows, columns)
