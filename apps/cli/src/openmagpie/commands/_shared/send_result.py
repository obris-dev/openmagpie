"""What a Send a test got back, said the same way by both test commands
(`magpie webhook test`, `magpie watch action test`): one line of where it
went and what came back (the status, the rows the receiver took, how long),
then each reason on a line of its own, since a reason's words may hold a `|`
(why it failed, the receiver's own words, an input a step's test went
without). Exits 1 without a 2xx."""

from __future__ import annotations

import typer

from openmagpie_schema.send_test import TestSendResponse
from openmagpie_schema.watch import StepTestResponse

from ... import console


def report_test(name: str, result: TestSendResponse) -> None:
    """Print what the test send to `name` got back; exit 1 when it didn't land."""
    facts = [f"HTTP {result.http_status}" if result.http_status is not None else ""]
    reasons = [result.error or ""]
    if isinstance(result, StepTestResponse):
        # What the receiver said, and the inputs a step's test went without.
        facts.append(_rows(result.accepted) if result.accepted is not None else "")
        reasons.append(result.detail or "")
        reasons += [_went_without(missing.key, missing.field) for missing in result.missing]
    if result.http_status is not None or result.duration_ms:
        facts.append(f"{result.duration_ms} ms")  # none when nothing was sent
    facts = [part for part in facts if part]
    if result.ok:
        console.success(" | ".join([f"Test sent to {name}", *facts]))
        for reason in filter(None, reasons):
            console.hint(f"  {reason}")
        return
    console.error(" | ".join([f"Test failed for {name}", *facts]))
    for reason in filter(None, reasons):
        console.error(f"  {reason}")
    raise typer.Exit(code=1)


def _rows(accepted: int) -> str:
    return "1 row" if accepted == 1 else f"{accepted} rows"


def _went_without(key: str, field: str) -> str:
    """An input from another step that a test sent empty: a test runs no other step."""
    return f"{key} went out empty: it's another step's {field}, and a test runs no other step."
