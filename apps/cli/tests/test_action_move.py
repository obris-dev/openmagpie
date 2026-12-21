"""`magpie watch action move <id> --rank N`, through the same dry-run
preview, prompt and apply as `add` and `edit` (`_run_action_mutation`): a
refused order stops before the prompt, a dry run saves nothing, piped input
needs --yes, and a declined prompt sends no move.

Stdlib unittest. Run with:
  make local-cli-test ARGS="-p test_action_move.py"
"""

from __future__ import annotations

import unittest
from typing import Any
from unittest import mock

import typer

from openmagpie.commands._shared import errors
from openmagpie.commands.watch import _action_move, _actions
from openmagpie.http.errors import ApiError
from openmagpie_schema.watch import WatchActionMutationResponse

STEP = {"id": "act-1", "kind": "log", "rank": 0, "config": {"delivery": "instant"}}
REFUSAL = "Step 3 (webhook) takes 'company' from Step 1 (extract), which has to run before it"


def _answer(*, dry_run: bool) -> WatchActionMutationResponse:
    return WatchActionMutationResponse.model_validate({"dry_run": dry_run, "action": STEP})


class MoveTests(unittest.TestCase):
    def setUp(self) -> None:
        self.api = mock.Mock()
        self.api.watch.move_action.side_effect = lambda _id, _rank, *, dry_run: _answer(dry_run=dry_run)

    def _run(self, *, dry_run: bool = False, yes: bool = True, tty: bool = True, confirm: bool = True) -> Any:
        """The command as typer runs it (its API errors handled at the boundary)."""
        self.console = mock.Mock()
        self.errors_console = mock.Mock()
        with (
            mock.patch.object(_action_move, "app_ctx", return_value=mock.Mock(api=self.api)),
            mock.patch.object(_action_move, "console", self.console),
            mock.patch.object(_actions, "console", self.console),
            mock.patch.object(errors, "console", self.errors_console),
            mock.patch.object(_actions, "_print_action_detail") as self.detail,
            mock.patch.object(_actions.sys.stdin, "isatty", return_value=tty),
            mock.patch.object(_actions.typer, "confirm", return_value=confirm) as self.confirm,
        ):
            _action_move.action_move("act-1", rank=0, dry_run=dry_run, yes=yes)

    def _sent(self) -> list[Any]:
        return self.api.watch.move_action.call_args_list

    def test_previews_it_asks_then_moves_it_as_add_and_edit_do(self) -> None:
        self._run(yes=False)
        self.assertEqual(self._sent(), [mock.call("act-1", 0, dry_run=True), mock.call("act-1", 0, dry_run=False)])
        self.assertEqual(self.detail.call_args.kwargs["title"], "Would move action act-1:")
        self.confirm.assert_called_once_with("Move this action?")
        self.console.success.assert_called_once_with("Moved action act-1 (log, rank 0)")

    def test_a_dry_run_shows_where_it_would_go_and_saves_nothing(self) -> None:
        self._run(dry_run=True)
        self.assertEqual(self._sent(), [mock.call("act-1", 0, dry_run=True)])
        self.console.warn.assert_called_once_with("Dry run only. Nothing was changed.")

    def test_a_refused_order_stops_before_the_prompt(self) -> None:
        self.api.watch.move_action.side_effect = ApiError(400, {"error": "step_out_of_order", "detail": REFUSAL})
        with self.assertRaises(typer.Exit):
            self._run(yes=False)
        self.assertEqual(self._sent(), [mock.call("act-1", 0, dry_run=True)])
        self.confirm.assert_not_called()
        self.errors_console.error.assert_called_once_with(f"Refused: {REFUSAL}")

    def test_a_declined_prompt_or_piped_input_without_yes_moves_nothing(self) -> None:
        for kwargs in ({"yes": False, "confirm": False}, {"yes": False, "tty": False}):
            with self.subTest(**kwargs):
                self.api.watch.move_action.reset_mock()
                with self.assertRaises(typer.Exit):
                    self._run(**kwargs)
                self.assertEqual(self._sent(), [mock.call("act-1", 0, dry_run=True)])

    def test_a_server_that_ignores_the_dry_run_is_caught_before_the_prompt(self) -> None:
        self.api.watch.move_action.side_effect = lambda _id, _rank, *, dry_run: _answer(dry_run=False)
        with self.assertRaises(typer.Exit):
            self._run(yes=False)
        self.confirm.assert_not_called()


if __name__ == "__main__":
    unittest.main()
