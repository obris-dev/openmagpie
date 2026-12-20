"""`magpie watch connect-bower` when the signal is saved but its action
isn't (the server's 409 `step_not_saved`): the server's words, then the
action that sends to it, ready to add, so a retry never makes a second
signal. Stdlib `unittest`; run with:
  uv run --package openmagpie python -m unittest discover -s apps/cli/tests
"""

from __future__ import annotations

import unittest
from typing import Any
from unittest import mock

import typer
import yaml
from test_watch_bower import _preview

from openmagpie.commands.watch import _bower
from openmagpie.http import ApiError

REFUSED = {
    "error": "step_not_saved",
    "detail": "The signal Mentions was saved, but the step wasn't (chain full). Point a step at Mentions.",
    "signal_id": "sg1",
    "signal_name": "Mentions",
    "column_map": {"f_company": {"step": "01EXT", "field": "company"}, "f_title": "title"},
}
MAP = {"f_company": {"step": "01EXT", "field": "company"}, "f_title": "title"}


class StepNotSavedTests(unittest.TestCase):
    def _refused(self, **options: Any) -> mock.Mock:
        """Connect with the real call answering the 409; the console it spoke to."""

        def answer(watch_id: str, body: Any, dry_run: bool = False) -> Any:
            if dry_run:
                return _preview()
            raise ApiError(409, REFUSED)

        stdin = mock.Mock()
        stdin.isatty.return_value = False
        api = mock.Mock()
        api.connect_bower.side_effect = answer
        args: dict[str, Any] = {
            "webhook_url": False,
            "new": True,
            "api_url": "",
            "name": "",
            "label": "",
            "fields": "",
            "digest": None,
            "rank": None,
            "file": None,
            "template": False,
            "output": None,
            "action": "",
            "dry_run": False,
            "yes": True,
        }
        with (
            mock.patch.object(_bower, "app_ctx") as ctx,
            mock.patch.object(_bower.sys, "stdin", stdin),
            mock.patch.object(_bower, "console") as console,
            mock.patch.object(_bower, "print_columns"),
            self.assertRaises(typer.Exit),
        ):
            ctx.return_value.api.watch = api
            _bower.connect_bower.__wrapped__("w1", **{**args, **options})
        return console

    def test_a_signal_saved_without_its_action_says_how_to_add_it_not_make_another(self) -> None:
        console = self._refused(digest=600, rank=2)
        console.error.assert_called_once_with(REFUSED["detail"])
        # FAILS (the action added last, after the steps it was put before) if --rank is dropped.
        self.assertIn("magpie watch action add --watch w1 --rank 2 -f step.yaml", console.hint.call_args.args[0])
        # FAILS (the saved signal thrown away, so a retry makes another) if the 409 isn't read.
        step = yaml.safe_load(console.log.call_args.args[0])
        self.assertEqual(
            step,
            {
                "kind": "bower",
                "config": {"signal_id": "sg1", "columns": MAP, "delivery": "digest", "digest_interval_seconds": 600},
            },
        )

    def test_with_action_it_says_what_to_set_on_that_action_its_own_url_cleared(self) -> None:
        console = self._refused(action="act9")
        self.assertIn("magpie watch action edit act9", console.hint.call_args.args[0])
        # FAILS (an edit the server refuses: its own url and a signal_id both) if url isn't cleared.
        self.assertEqual(
            yaml.safe_load(console.log.call_args.args[0]), {"url": None, "signal_id": "sg1", "columns": MAP}
        )


if __name__ == "__main__":
    unittest.main()
