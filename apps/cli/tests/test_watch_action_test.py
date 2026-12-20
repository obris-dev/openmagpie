"""`magpie watch action test`: a saved step's test, said as `webhook test`
says one (`report_test`), and a failure exits 1."""

from __future__ import annotations

import unittest
from unittest import mock

import typer

from openmagpie.commands._shared import errors, send_result
from openmagpie.commands.watch import _action_test
from openmagpie.http import ApiError
from openmagpie_schema.watch import StepTestResponse, WatchActionWire, build_watch_action_wire
from openmagpie_schema.watch_actions import MissingInput


def _bower(resource_name: str | None = "Hiring leads", **config: object) -> WatchActionWire:
    return build_watch_action_wire(
        id="act1",
        kind="bower",
        rank=1,
        config={"delivery": "instant", "columns": {"c_title": "title"}, **config},
        resource_name=resource_name,
    )


class ActionTestTests(unittest.TestCase):
    def _run(
        self, result: StepTestResponse | ApiError, step: WatchActionWire | None = None
    ) -> tuple[mock.Mock, mock.Mock, int]:
        """Run the command whole (its error handling included); the API, what
        it printed, and its exit code."""
        api = mock.Mock()
        api.watch.get_action.return_value = step or _bower(signal_id="sg1")
        if isinstance(result, ApiError):
            api.watch.test_action.side_effect = result
        else:
            api.watch.test_action.return_value = result
        code = 0
        with (
            mock.patch.object(_action_test, "app_ctx", return_value=mock.Mock(api=api)),
            mock.patch.object(send_result, "console") as console,
            mock.patch.object(errors, "console", new=console),
            mock.patch.object(errors, "_server_url", return_value="https://magpie.example.com"),
        ):
            try:
                _action_test.action_test("act1")
            except typer.Exit as exc:
                code = exc.exit_code
        return api, console, code

    def test_a_test_that_landed_says_where_and_how_many_rows(self) -> None:
        api, console, code = self._run(StepTestResponse(ok=True, http_status=200, accepted=1, duration_ms=180))
        # The step is read first (for its name), then tested.
        self.assertEqual([call[0] for call in api.watch.mock_calls], ["get_action", "test_action"])
        api.watch.test_action.assert_called_once_with("act1")
        console.success.assert_called_once_with("Test sent to Hiring leads (sg1) | HTTP 200 | 1 row added | 180 ms")
        self.assertEqual(code, 0)
        _, console, _ = self._run(StepTestResponse(ok=True, http_status=202, accepted=3, duration_ms=90))
        console.success.assert_called_once_with("Test sent to Hiring leads (sg1) | HTTP 202 | 3 rows added | 90 ms")

    def test_a_refusal_says_the_steps_words_and_openbowers_and_exits_1(self) -> None:
        refused = StepTestResponse(
            ok=False,
            http_status=413,
            error="OpenBower refused the rows.",
            detail="The push is over 4 MiB.",
            duration_ms=90,
        )
        _, console, code = self._run(refused)
        self.assertEqual(
            console.error.call_args_list,
            [
                mock.call("Test failed for Hiring leads (sg1) | HTTP 413 | 90 ms"),
                mock.call("  OpenBower refused the rows."),
                mock.call("  The push is over 4 MiB."),
            ],
        )
        self.assertEqual(code, 1)

    def test_an_input_from_another_step_is_said_in_the_servers_words(self) -> None:
        missing = MissingInput(key="c_company", step="ext1", field="company", reason="not_run")
        said = "c_company went out empty: Step 1 (extract) fills it when the watch runs."
        landed = StepTestResponse(
            ok=True, http_status=200, accepted=1, duration_ms=80, missing=[missing], went_empty=[said]
        )
        _, console, _ = self._run(landed)
        console.hint.assert_called_once_with(f"  {said}")

    def test_a_step_with_its_own_url_is_named_by_itself(self) -> None:
        own = _bower(resource_name=None, url="https://own.example.com/***")
        _, console, _ = self._run(StepTestResponse(ok=False, error="Couldn't reach it.", duration_ms=5000), step=own)
        self.assertEqual(console.error.call_args_list[0], mock.call("Test failed for action act1 (bower) | 5000 ms"))

    def test_a_test_that_never_went_out_says_no_time(self) -> None:
        gone = StepTestResponse(ok=False, error="The saved OpenBower signal this step sends to is gone.")
        _, console, _ = self._run(gone)
        self.assertEqual(
            console.error.call_args_list,
            [
                mock.call("Test failed for Hiring leads (sg1)"),
                mock.call("  The saved OpenBower signal this step sends to is gone."),
            ],
        )

    def test_a_step_that_sends_nowhere_is_refused_in_the_servers_words(self) -> None:
        body = {"error": "step_not_testable", "detail": "A log step doesn't send anywhere, so it has no test to send."}
        _, console, code = self._run(ApiError(400, body))
        console.error.assert_called_once_with("Refused: A log step doesn't send anywhere, so it has no test to send.")
        self.assertEqual(code, 1)

    def test_an_older_server_without_the_test_says_to_update_it(self) -> None:
        _, console, code = self._run(ApiError(404, "<!DOCTYPE html><title>Page not found</title>"))
        self.assertIn("doesn't have this command yet", console.error.call_args.args[0])
        self.assertEqual(code, 1)


if __name__ == "__main__":
    unittest.main()
