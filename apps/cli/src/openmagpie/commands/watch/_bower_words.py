"""What `magpie watch connect-bower` says: its words for a new signal, an
existing one not saved yet, and one already saved (as `openbower signal
create` / `import` say them), and the columns a connect fills."""

from __future__ import annotations

from dataclasses import dataclass

from openmagpie_schema.watch import BowerConnectInput, BowerConnectNew, BowerConnectResponse
from openmagpie_schema.watch_actions import StepOutput

from ... import console
from .._shared.signal_columns import column_label


@dataclass(frozen=True)
class Words:
    """What a connect says, as `openbower signal create` / `import` say it,
    each with `{name}` / `{id}` for the signal (its name and id here)."""

    preview: str
    question: str
    done: str


# A new signal; an existing one not saved yet; one already saved.
NEW = Words(
    preview="Would create signal {name} in OpenBower, with these columns:",
    question="Create the signal and send the action to it?",
    done="Created signal {name} ({id})",
)
IMPORT = Words(
    preview="Would import signal {name}, filling these columns:",
    question="Import the signal and send the action to it?",
    done="Imported signal {name} ({id})",
)
SAVED = Words(
    preview="Would send to signal {name} ({id}), already saved, filling these columns:",
    question="Send the action to it?",
    done="Signal {name} ({id}) was already saved",
)


def words_for(body: BowerConnectInput, preview: BowerConnectResponse) -> Words:
    """Which words: a dry run of an existing signal names its id here once it's saved."""
    if isinstance(body, BowerConnectNew):
        return NEW
    return SAVED if preview.signal_id else IMPORT


def print_columns(title: str, response: BowerConnectResponse, body: BowerConnectInput) -> None:
    console.log(title)
    for column in response.columns:
        if column.field:
            source = (
                f"{column.source.field} (action {column.source.step})"
                if isinstance(column.source, StepOutput)
                else column.field
            )
            console.log(f"  {column_label(column.label, column.key, column.type)} <- {source}")
    blank = [column_label(column.label, column.key) for column in response.columns if not column.field]
    if blank:
        why = "no chosen field matches" if response.left_out_fields else "no post field matches"
        console.log(f"Left blank ({why}): {', '.join(blank)}")
    if response.unmatched_fields:
        console.log(f"Not sent (no column takes them): {', '.join(response.unmatched_fields)}")
    if response.left_out_fields:
        why = "left out by --fields" if body.fields else "add them as columns with -f, or in $EDITOR"
        console.log(f"Not sent ({why}): {', '.join(response.left_out_fields)}")
