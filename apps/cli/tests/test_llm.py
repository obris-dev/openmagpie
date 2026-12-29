"""`magpie llm list`: one row per model a step can run on, each LLM
connection's as last checked, the default connection and each one's default
model marked (listed even when it isn't served); its state in one word and
as the server says it; an API this magpie doesn't know said. Stdlib
`unittest`; run with:
  uv run --package openmagpie python -m unittest discover -s apps/cli/tests
"""

from __future__ import annotations

import io
import json
import unittest
from contextlib import redirect_stdout
from datetime import UTC, datetime
from typing import Any
from unittest import mock

from openmagpie.commands import llm
from openmagpie.commands._shared.upgrade import UPGRADE_HINT
from openmagpie.commands.llm import LLMState
from openmagpie_schema.engine import EngineListResponse, EngineStatus

NOW = datetime.now(UTC)


def _engine(**fields: Any) -> EngineStatus:
    given: dict[str, Any] = {"kind": "openai_compat", "connection_id": "c1", "name": "home", "default_model": "m1"}
    return EngineStatus.model_validate(given | {"available": True, "checked_at": NOW} | fields)


class ModelRowTests(unittest.TestCase):
    def test_each_model_is_a_row_its_default_marked(self) -> None:
        rows = llm.model_rows(_engine(available_models=["m1", "m2"]), "c1")
        # FAILS (no row marked) if the connection's default model isn't marked.
        self.assertEqual([(r.model, r.is_default_model) for r in rows], [("m1", True), ("m2", False)])
        self.assertTrue(all(r.is_default_connection and r.state == LLMState.AVAILABLE for r in rows))

    def test_another_connection_isnt_the_default(self) -> None:
        (row,) = llm.model_rows(_engine(available_models=["m1"]), "c2")
        # FAILS (every connection marked) if the default connection isn't the one the server names.
        self.assertFalse(row.is_default_connection)

    def test_a_default_model_it_doesnt_serve_is_still_listed(self) -> None:
        rows = llm.model_rows(_engine(available_models=["m2"], problem="It doesn't serve m1."), "c1")
        # FAILS (no default model in the list, yet a step runs on it) if only served models get rows.
        self.assertEqual([(r.model, r.is_default_model) for r in rows], [("m2", False), ("m1", True)])
        self.assertEqual((rows[1].state, rows[1].problem), (LLMState.PROBLEM, "It doesn't serve m1."))

    def test_one_that_lists_none_keeps_a_row_for_its_default_model(self) -> None:
        down = _engine(available=False, unreachable_reason="Can't reach it.")
        # FAILS (the connection missing from the list) if a connection with no models drops out.
        (row,) = llm.model_rows(down, "c1")
        self.assertEqual(
            (row.model, row.state, row.unreachable_reason), ("m1", LLMState.UNREACHABLE, "Can't reach it.")
        )

    def test_its_state(self) -> None:
        cases = {
            LLMState.NOT_CHECKED: _engine(available=False, checked_at=None),
            LLMState.CHECKING: _engine(available=False, checked_at=None, checking=True),
            LLMState.UNREACHABLE: _engine(available=False),
            # A server older than kept checks sends no check time: its answer still counts.
            LLMState.AVAILABLE: _engine(checked_at=None),
        }
        for state, engine in cases.items():
            with self.subTest(state):
                # FAILS ("not_checked" for a reachable LLM on an older server) if what's missing is read first.
                self.assertEqual(llm.state_of(engine), state)


class LLMListTests(unittest.TestCase):
    def _list(self, listed: EngineListResponse) -> tuple[list[dict[str, Any]], mock.Mock]:
        out = io.StringIO()
        with mock.patch.object(llm, "app_ctx") as ctx, mock.patch.object(llm, "console") as console:
            console.EMPTY = "-"
            ctx.return_value.api.engine.list.return_value = listed
            with redirect_stdout(out):
                llm.list_.__wrapped__(columns=None, transpose=False, print_columns=False, jsonl=True, output=None)
        return [json.loads(line) for line in out.getvalue().splitlines()], console

    def test_jsonl_is_one_object_per_model_the_default_connection_first(self) -> None:
        listed = EngineListResponse(
            items=[
                _engine(available_models=["m1", "m2"]),
                _engine(connection_id="c2", name="cloud", default_model="g"),
            ],
            default_kind="openai_compat",
            default_connection_id="c1",
        )
        rows, console = self._list(listed)
        self.assertEqual(
            [(r["connection_name"], r["model"]) for r in rows], [("home", "m1"), ("home", "m2"), ("cloud", "g")]
        )
        self.assertEqual([r["is_default_connection"] for r in rows], [True, True, False])
        # FAILS (state only as words a script must parse) if the server's fields aren't in the row.
        self.assertEqual((rows[0]["state"], rows[0]["available"], rows[0]["problem"]), ("available", True, None))
        console.warn.assert_not_called()

    def test_an_api_this_magpie_doesnt_know_is_said(self) -> None:
        listed = EngineListResponse(
            items=[_engine(kind="anthropic", name="claude")], default_kind="anthropic", default_connection_id="c1"
        )
        rows, console = self._list(listed)
        self.assertEqual(len(rows), 1)
        # FAILS (listed with no word) if a newer server's API isn't said.
        self.assertIn("claude speaks an API this magpie doesn't know", console.warn.call_args.args[0])
        console.hint.assert_called_once_with(UPGRADE_HINT)


if __name__ == "__main__":
    unittest.main()
