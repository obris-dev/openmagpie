"""A new signal's name and columns for `magpie watch connect-bower --new`,
as a file (`-f`) or in $EDITOR: the server's starting columns (a dry run's:
the outputs of the actions before it, then the post's title and url, at
most 128) to
rename, remove or add to, each on a line of its own. Below them, the first
few other fields the action could send, commented out to uncomment, then
how to list the rest (`watch action fields`), so the file stays short
however many there are. A column's source is a post field (`title`) or
another action's output (`{step: <action_id>, field: <name>}`, as an
action's config names it); its type is the server's, from the source."""

from __future__ import annotations

import yaml
from pydantic import BaseModel, ConfigDict, Field

from openmagpie_schema.watch import BowerConnectResponse, NewSignalColumn, StepInputsResponse
from openmagpie_schema.watch_actions import InputRef, StepOutput
from openmagpie_schema.watch_enums import BowerColumnType

from .._shared import _parse_yaml_or_abort
from ._action_fields import field_rows, from_words

# How many other fields the file lists to uncomment, before saying how to list the rest.
MORE_LISTED = 10

_HEAD = (
    "# The new signal: its name, and a column for each value it sends, one\n"
    "# column a line. Rename a column by editing its label, remove one by\n"
    "# deleting its line, add one by uncommenting it. The server gives each\n"
    "# column its type.\n"
)

type Source = str | dict[str, str]


def columns_seed(preview: BowerConnectResponse, fields: StepInputsResponse, *, more: str) -> str:
    """The file to edit: the name and the columns a dry run would make, then
    up to `MORE_LISTED` of the other `fields` (the outputs of actions before
    it, then the post's fields, then, from a server older than the rule that
    an action takes values only from actions above it, outputs of actions
    after it, marked: they're empty when it sends), each with its label and type as the server
    says, commented out, then `more`, the command listing them all."""
    starting = [(c.label, _written(c.source)) for c in preview.columns if c.source is not None]
    taken = {_key(source) for _label, source in starting}
    rows = [row for row in field_rows(fields) if _key(row.write_as) not in taken]
    before = [row for row in rows if row.step and not row.runs_after]
    after = [row for row in rows if row.step and row.runs_after]
    post = [row for row in rows if not row.step]
    others = [
        (row.label, row.write_as, f"{row.column_type or BowerColumnType.TEXT}, from {from_words(row)}")
        for row in before
    ]
    others += [(row.label, row.write_as, row.column_type or "") for row in post]
    others += [
        (
            row.label,
            row.write_as,
            f"{row.column_type or BowerColumnType.TEXT}, from {from_words(row)}: empty when it sends",
        )
        for row in after
    ]
    listed = others[:MORE_LISTED]
    lines = [
        _HEAD + yaml.safe_dump({"name": preview.signal_name}, sort_keys=False, allow_unicode=True).rstrip("\n"),
        "columns:",
    ]
    lines += [f"  - {_entry(label, source)}" for label, source in starting]
    if listed:
        lines.append("  # Other fields it could send:")
        lines += [
            f"  # - {_entry(label, source)}  # {about}" if about else f"  # - {_entry(label, source)}"
            for label, source, about in listed
        ]
    if rest := len(others) - len(listed):
        lines.append(f"  # and {rest} more: {more}")
    return "\n".join(lines) + "\n"


class _FileColumn(NewSignalColumn):
    """A column as the file writes it: a key it doesn't know (a `type:`,
    which the server gives from the source) is refused, not dropped."""

    model_config = ConfigDict(extra="forbid")


class NewSignalFile(BaseModel):
    """The file: the signal's `name` (empty or left out keeps --name or the
    watch's) and its `columns`, at least one. A key it doesn't know is
    refused, so a typo isn't dropped."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    columns: list[_FileColumn] = Field(min_length=1)


def parse_columns(text: str) -> NewSignalFile:
    """The edited file, read as every config file is (`_parse_yaml_or_abort`)."""
    return _parse_yaml_or_abort(text, NewSignalFile)


def _written(source: InputRef) -> Source:
    """A column's source as the file writes it: a post field by name, another
    action's output as `{step, field}`."""
    return source.model_dump() if isinstance(source, StepOutput) else source


def _key(source: Source) -> tuple[str, str]:
    return (source["step"], source["field"]) if isinstance(source, dict) else ("", source)


def _entry(label: str, source: Source) -> str:
    """One column on one line (YAML's flow form), so adding one is uncommenting a line."""
    return yaml.safe_dump(
        {"label": label, "source": source}, default_flow_style=True, sort_keys=False, width=1000, allow_unicode=True
    ).strip()
