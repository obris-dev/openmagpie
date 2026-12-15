"""`magpie watch action inputs <id>`: what a step's input map can take.

A list view like `watch action list`: one row per value the step's `fields`
(or `columns`) map can name, the item's fields and every other step's
outputs, each with what to write in the map for it (`write_as`), so
`--jsonl` is one object per row and `--columns` / `--transpose` work as
everywhere. Wraps `GET /v1/actions/<id>/inputs`.
"""

from __future__ import annotations

import json

import typer
from pydantic import BaseModel

from openmagpie_schema.watch import StepInputsResponse

from ...context import app_ctx
from .._shared import (
    _columns_option,
    _emit_columns_items,
    _handle_api_errors,
    _jsonl_rows_option,
    _list_output_option,
    _print_columns_option,
    _transpose_option,
    col,
)
from ._apps import action_app

NOTHING_TO_TAKE = "Nothing to take yet: the watch's feeds have no sources, and no other step has outputs."


class StepInputRow(BaseModel):
    """One value a step's map can take: where it's from (`item`, or the step
    as `watch action list` ranks it), the field, its label, the step's id,
    rank and kind (None for an item field), and what to write in the map for
    it (`write_as`: the field's name, or `{"step", "field"}`)."""

    source: str
    field: str
    label: str
    step: str | None = None
    rank: int | None = None
    kind: str | None = None
    write_as: str | dict[str, str]


def _pasteable(value: object) -> str:
    """WRITE AS as the table shows it: another step's output as JSON, so it
    pastes into YAML as is (a field named `true` stays a string). `--jsonl`
    carries the object itself."""
    return json.dumps(value) if isinstance(value, dict) else str(value)


_INPUT_COLUMNS = [col("FROM:source"), col("FIELD:field"), col("WRITE AS:write_as", width=0, fmt=_pasteable)]


@action_app.command("inputs")
@_handle_api_errors
def action_inputs(
    action_id: str = typer.Argument(..., help="Action id (from `magpie watch action list`)."),
    columns: str | None = _columns_option(),
    transpose: bool = _transpose_option("input"),
    print_columns: bool = _print_columns_option("input"),
    jsonl: bool = _jsonl_rows_option("input"),
    output: str | None = _list_output_option(paginated=False),
) -> None:
    """List what this step's `fields` or `columns` can take.

    One row per value: an item field, or another step's output, with what to
    write in the map for it (WRITE AS: an item field by name, another step's
    output as `{"step": <id>, "field": <name>}`)."""
    _emit_columns_items(
        items=input_records(app_ctx().api.watch.get_action_inputs(action_id)),
        record_of=lambda row: row.model_dump(mode="json"),
        default_columns=_INPUT_COLUMNS,
        columns=columns,
        transpose=transpose,
        print_columns=print_columns,
        jsonl=jsonl,
        output=output,
        empty_msg=NOTHING_TO_TAKE,
    )


def input_records(inputs: StepInputsResponse) -> list[StepInputRow]:
    """One row per value the map can take: the item's fields, then each other
    step's outputs."""
    rows = [
        StepInputRow(source="item", field=option.field, label=option.label, write_as=option.field)
        for option in inputs.item
    ]
    rows += [
        StepInputRow(
            source=f"rank {step.rank} ({step.kind})",
            field=name,
            label=name,
            step=step.step,
            rank=step.rank,
            kind=step.kind,
            write_as={"step": step.step, "field": name},
        )
        for step in inputs.steps
        for name in step.fields
    ]
    return rows
