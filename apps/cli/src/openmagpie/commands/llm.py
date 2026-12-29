"""`magpie llm list`: what a semantic filter or Extract step can run on.

One row per model, as the web's Model picker lists them: each of the
account's LLM connections, the default first, with the models it last
reported and its default model (listed even when it doesn't serve it), and
its state when last checked. It reads what each connection last reported
(`GET /v1/engines`; a default never checked is asked once, on the first
read); `magpie connection check <id>` asks one now. The connections
themselves are `magpie connection` (`--kind llm`)."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

import typer
from pydantic import BaseModel

from openmagpie_schema.connections import ConnectionKind, LLMApi
from openmagpie_schema.engine import EngineStatus

from .. import console
from ..context import app_ctx
from ._shared import (
    _columns_option,
    _emit_columns_items,
    _handle_api_errors,
    _jsonl_rows_option,
    _list_output_option,
    _print_columns_option,
    _transpose_option,
    _ts,
    col,
)
from ._shared.connections import create_command
from ._shared.upgrade import UPGRADE_HINT

llm_app = typer.Typer(no_args_is_help=True)

NO_LLMS = f"No LLM connections yet. Try `{create_command(ConnectionKind.LLM)}`."


class LLMState(StrEnum):
    """A connection's state when last checked: it works; it answers but a
    setting is wrong (`problem`); it can't be reached (`unreachable_reason`);
    or no check has finished yet (one running, or none)."""

    AVAILABLE = "available"
    PROBLEM = "problem"
    UNREACHABLE = "unreachable"
    CHECKING = "checking"
    NOT_CHECKED = "not_checked"


class LLMModelRow(BaseModel):
    """One model a step can run on: its connection (id, name, whether it's
    the account's default), the model and whether it's the connection's
    default model, and the connection's state when last checked, in one
    word (`state`) and as the server says it (`available`, `problem`,
    `unreachable_reason`, `checking`, `checked_at`)."""

    connection_id: str | None
    connection_name: str
    is_default_connection: bool
    model: str
    is_default_model: bool
    state: LLMState
    available: bool
    problem: str | None
    unreachable_reason: str | None
    checking: bool
    checked_at: datetime | None


def _yes(value: object) -> str:
    return "yes" if value else console.EMPTY


_LLM_COLUMNS = [
    col("ID:connection_id"),
    col("CONNECTION:connection_name"),
    col("DEFAULT LLM:is_default_connection", fmt=_yes),
    col("MODEL:model"),
    col("DEFAULT MODEL:is_default_model", fmt=_yes),
    col("STATE:state"),
    col("PROBLEM:problem", width=48),
    col("UNREACHABLE:unreachable_reason", width=48),
    col("CHECKED:checked_at", fmt=_ts),
]


@llm_app.command("list")
@_handle_api_errors
def list_(
    columns: str | None = _columns_option(),
    transpose: bool = _transpose_option("model"),
    print_columns: bool = _print_columns_option("model"),
    jsonl: bool = _jsonl_rows_option("model"),
    output: str | None = _list_output_option(paginated=False),
) -> None:
    """List the models a step can run on: each LLM connection's, the default first.

    As last checked (CHECKED): `magpie connection check <connection_id>`
    asks one now. A step runs on the connection its `connection_id` names
    (null: the default) and on that connection's default model (DEFAULT
    MODEL) unless its `engine.model` names another."""
    listed = app_ctx().api.engine.list()
    _emit_columns_items(
        items=[row for engine in listed.items for row in model_rows(engine, listed.default_connection_id)],
        record_of=lambda row: row.model_dump(mode="json"),
        default_columns=_LLM_COLUMNS,
        columns=columns,
        transpose=transpose,
        print_columns=print_columns,
        jsonl=jsonl,
        output=output,
        empty_msg=NO_LLMS,
    )
    say_newer_apis(listed.items)


def model_rows(engine: EngineStatus, default_connection_id: str | None) -> list[LLMModelRow]:
    """A connection's rows: one per model it lists, and its default model
    when it isn't among them (a step that names none runs on it), so a
    connection never drops out of the list."""
    models = list(engine.available_models)
    if engine.default_model not in models:
        models.append(engine.default_model)
    state = state_of(engine)
    return [
        LLMModelRow(
            connection_id=engine.connection_id,
            connection_name=engine.name,
            is_default_connection=engine.connection_id is not None and engine.connection_id == default_connection_id,
            model=model,
            is_default_model=bool(model) and model == engine.default_model,
            state=state,
            available=engine.available,
            problem=engine.problem,
            unreachable_reason=engine.unreachable_reason,
            checking=engine.checking,
            checked_at=engine.checked_at,
        )
        for model in models
    ]


def state_of(engine: EngineStatus) -> LLMState:
    """What the last check said, before what's missing: a server older than
    kept checks sends no check time, and its answer still counts."""
    if engine.available:
        return LLMState.PROBLEM if engine.problem else LLMState.AVAILABLE
    if engine.unreachable_reason:
        return LLMState.UNREACHABLE
    if engine.checked_at is None:
        return LLMState.CHECKING if engine.checking else LLMState.NOT_CHECKED
    return LLMState.UNREACHABLE


def say_newer_apis(engines: list[EngineStatus]) -> None:
    """Under the list: each connection that speaks an API this magpie
    doesn't know (a newer server's), then the hint once, on stderr so
    `--jsonl` stays clean."""
    known = {api.value for api in LLMApi}
    newer = [engine for engine in engines if engine.kind not in known]
    for engine in newer:
        console.warn(
            f"LLM {engine.name or engine.connection_id} speaks an API this magpie doesn't know ({engine.kind})."
        )
    if newer:
        console.hint(UPGRADE_HINT)
