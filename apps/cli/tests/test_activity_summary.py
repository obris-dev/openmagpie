"""`magpie activity summary`'s two tables: what the action finished in the
window, and the live backlog, a paused watch's held runs included."""

from __future__ import annotations

import unittest
from unittest import mock

from openmagpie.commands.activity import _print_summary
from openmagpie_schema.watch import WatchActionRunListResponse


def _tables(summary: dict) -> list[list[tuple[str, str]]]:
    resp = WatchActionRunListResponse.model_validate({"summary": summary})
    with (
        mock.patch("openmagpie.commands.activity.console.table") as table,
        mock.patch("openmagpie.commands.activity.console.log"),
        mock.patch("openmagpie.commands.activity.console.header"),
    ):
        _print_summary("01A", resp)
    return [list(call.args[0]) for call in table.call_args_list]


class SummaryTablesTests(unittest.TestCase):
    def test_held_runs_are_backlog_not_finished(self) -> None:
        evaluated, backlog = _tables(
            {"window": "7d", "since": "2026-12-01T00:00:00Z", "pending": 1, "running": 0, "retrying": 0, "paused": 4}
        )
        self.assertIn(("paused", "4"), backlog)
        self.assertNotIn("paused", [label for label, _ in evaluated])
