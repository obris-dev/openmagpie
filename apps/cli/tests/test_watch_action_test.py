"""`magpie watch action test`: a saved step's test, said in one line, and a
failure exits 1."""

from __future__ import annotations

import unittest
from unittest import mock

import typer

from openmagpie.commands.watch import _action_test
from openmagpie_schema.watch import StepTestResponse, WatchActionWire, build_watch_action_wire

SIGNAL_URL = "https://bower.example.com/v1/signals/01SIG/ingest/***"


def _bower(**config: object) -> WatchActionWire:
    return build_watch_action_wire(
        id="act1",
        kind="bower",
        rank=1,
        config={"delivery": "instant", "columns": {"c_title": "title"}, **config},
        resource_name="Hiring leads",
    )


class ActionTestTests(unittest.TestCase):
    def _run(self, result: StepTestResponse, step: WatchActionWire | None = None) -> tuple[mock.Mock, mock.Mock, int]:
        api = mock.Mock()
        api.watch.get_action.return_value = step or _bower(signal_id="sg1")
        api.watch.test_action.return_value = result
        code = 0
        with (
            mock.patch.object(_action_test, "app_ctx", return_value=mock.Mock(api=api)),
            mock.patch.object(_action_test, "console") as console,
        ):
            try:
                _action_test.test.__wrapped__("act1")
            except typer.Exit as exc:
                code = exc.exit_code
        return api, console, code

    def test_a_test_that_landed_says_where_and_how_many_rows(self) -> None:
        api, console, code = self._run(StepTestResponse(ok=True, http_status=200, accepted=1, duration_ms=180))
        api.watch.test_action.assert_called_once_with("act1")
        console.success.assert_called_once_with("Test sent to Hiring leads (sg1) | HTTP 200 | 1 row | 180 ms")
        self.assertEqual(code, 0)

    def test_a_refusal_says_the_steps_words_and_openbowers_and_exits_1(self) -> None:
        refused = StepTestResponse(
            ok=False,
            http_status=400,
            error="OpenBower refused the rows.",
            detail="Row 1: c_title is too long",
            duration_ms=90,
        )
        _, console, code = self._run(refused)
        console.error.assert_called_once_with(
            "Test failed for Hiring leads (sg1) | HTTP 400 | OpenBower refused the rows. | Row 1: c_title is too long | 90 ms"
        )
        self.assertEqual(code, 1)

    def test_a_step_with_its_own_url_is_named_by_itself(self) -> None:
        own = _bower(url="https://own.example.com/***")
        _, console, _ = self._run(StepTestResponse(ok=False, error="Couldn't reach it.", duration_ms=5000), step=own)
        console.error.assert_called_once_with("Test failed for step act1 (bower) | Couldn't reach it. | 5000 ms")


if __name__ == "__main__":
    unittest.main()
