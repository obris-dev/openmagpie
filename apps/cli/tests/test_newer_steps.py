"""A step whose settings this magpie can't read (a newer server's shape): the
watch still reads and the step says so with a hint to upgrade (not that it's
corrupt), and every edit of it is refused, `-f` included, with the same hint.

Stdlib unittest. Run with:
  uv run --package openmagpie python -m unittest discover -s apps/cli/tests
"""

from __future__ import annotations

import io
import json
import unittest
from typing import Any
from unittest import mock

import typer

from openmagpie.commands._shared.webhook_auth import AuthChoice
from openmagpie.commands.watch import _action_auth, _action_config, _actions, _crud, _newer_steps, _render
from openmagpie.commands.watch._newer_steps import UPGRADE_HINT
from openmagpie_schema.watch import WatchView, watch_action_wire_adapter

NEWER = "This magpie can't read step act-new's settings: they're newer than this version."

# A webhook step in a shape this version's model doesn't know: an auth kind
# a later release added.
NEWER_STEP = {
    "id": "act-new",
    "kind": "webhook",
    "rank": 0,
    "config": {"url": "https://hooks.example.com/***", "delivery": "instant", "auth": {"kind": "signed", "key": "***"}},
}
OWN = {
    "id": "act-own",
    "kind": "webhook",
    "rank": 1,
    "config": {"url": "https://own.example.com/***", "delivery": "instant"},
}
EDITED = "kind: webhook\nconfig: {url: 'https://h.example.com/x', delivery: instant}\n"
CORRUPT = {"id": "act-bad", "kind": "log", "rank": 2, "config": None}


def _watch(*actions: dict[str, Any]) -> WatchView:
    return WatchView.model_validate(
        {"id": "w1", "name": "Hiring", "is_active": True, "feed_ids": [], "user_id": "u1", "actions": list(actions)}
    )


class ReadsTests(unittest.TestCase):
    def test_one_step_it_cant_read_doesnt_fail_the_watch(self) -> None:
        watch = _watch(NEWER_STEP, OWN)
        newer, own = watch.actions
        self.assertEqual((newer.config, newer.config_unreadable), (None, True))
        self.assertFalse(own.config_unreadable)
        assert own.config is not None
        # A step's id, rank or kind still has to read: only its settings are let go.
        with self.assertRaises(ValueError):
            watch_action_wire_adapter.validate_python({**NEWER_STEP, "rank": "first"})

    def test_watch_get_says_so_under_the_chain_and_hints_to_upgrade(self) -> None:
        with mock.patch.object(_newer_steps, "console") as console:
            _render._print_watch(_watch(NEWER_STEP, OWN), "Watch w1")
        console.warn.assert_called_once_with(NEWER)
        console.hint.assert_called_once_with(UPGRADE_HINT)

    def test_action_get_says_newer_for_a_newer_step_and_corrupt_for_a_corrupt_one(self) -> None:
        with (
            mock.patch.object(_newer_steps, "console") as newer,
            mock.patch.object(_actions, "console") as corrupt,
            mock.patch.object(_actions, "_print_detail"),
        ):
            _actions._print_action_detail(watch_action_wire_adapter.validate_python(NEWER_STEP))
            _actions._print_action_detail(watch_action_wire_adapter.validate_python(CORRUPT))
        newer.warn.assert_called_once_with(NEWER)
        newer.hint.assert_called_once_with(UPGRADE_HINT)
        self.assertIn("corrupt at rest", corrupt.warn.call_args.args[0])


class JsonlTests(unittest.TestCase):
    def test_jsonl_marks_a_step_it_cant_read_and_leaves_the_rest_as_sent(self) -> None:
        watch = _watch(NEWER_STEP, OWN)
        newer, own = json.loads(_newer_steps.watch_json(watch))["actions"]
        self.assertEqual((newer["config"], newer["config_unreadable"]), (None, True))
        self.assertNotIn("config_unreadable", own)
        # A step it reads prints as it always has.
        self.assertEqual(_newer_steps.step_json(watch.actions[1]), watch.actions[1].model_dump_json())
        self.assertTrue(json.loads(_newer_steps.step_json(watch.actions[0]))["config_unreadable"])


class ConfigReadTests(unittest.TestCase):
    def test_action_config_with_no_key_says_what_it_cant_show(self) -> None:
        api = mock.Mock()
        api.watch.get_action.return_value = watch_action_wire_adapter.validate_python(NEWER_STEP)
        with (
            mock.patch.object(_action_config, "app_ctx", return_value=mock.Mock(api=api)),
            mock.patch.object(_newer_steps, "console") as console,
        ):
            _action_config.action_config.__wrapped__("act-new", None, None, secret=False, dry_run=False, yes=True)
        console.warn.assert_called_once_with(NEWER)
        console.hint.assert_called_once_with(UPGRADE_HINT)
        api.watch.edit_action.assert_not_called()


class EditsTests(unittest.TestCase):
    """Each edit is refused before anything is sent."""

    def setUp(self) -> None:
        self.api = mock.Mock()
        self.api.watch.get.return_value = _watch(NEWER_STEP, OWN)
        self.api.watch.get_action.return_value = watch_action_wire_adapter.validate_python(NEWER_STEP)
        self.ctx = mock.Mock(api=self.api)

    def _refused(self, module: Any, run: Any) -> None:
        """`run` is refused with the newer-step error and the upgrade hint,
        before anything is read from a file or sent."""
        self.setUp()  # fresh mocks for each command
        with (
            mock.patch.object(module, "app_ctx", return_value=self.ctx),
            mock.patch.object(_newer_steps, "console") as console,
            # A file or stdin holding a step that would apply, so an edit that
            # isn't refused gets as far as sending it.
            mock.patch.object(module, "_read_file_or_abort", create=True, return_value=EDITED) as read_file,
            mock.patch("sys.stdin", io.StringIO(EDITED)),
            # The editor saves what it was given, so an edit that isn't refused
            # carries on rather than waiting on one.
            mock.patch.object(module, "_open_editor_or_abort", create=True, side_effect=lambda seed: seed),
            self.assertRaises(typer.Exit),
        ):
            run()
        self.api.watch.edit_action.assert_not_called()
        self.api.watch.update.assert_not_called()
        read_file.assert_not_called()
        console.error.assert_called_once_with(NEWER)
        console.hint.assert_called_once_with(UPGRADE_HINT)

    def test_every_edit_of_it_is_refused(self) -> None:
        edit = _actions.action_edit.__wrapped__
        whole = _crud.edit.__wrapped__
        runs = {
            "action edit": (_actions, lambda: edit("act-new", file=None, dry_run=False, yes=True)),
            "action edit -f": (_actions, lambda: edit("act-new", file="step.yaml", dry_run=False, yes=True)),
            "action edit -f -": (_actions, lambda: edit("act-new", file="-", dry_run=False, yes=True)),
            "action auth": (
                _action_auth,
                lambda: _action_auth.action_auth.__wrapped__(
                    "act-new", AuthChoice.BEARER, username=None, header=None, dry_run=False, yes=True
                ),
            ),
            "action config": (
                _action_config,
                lambda: _action_config.action_config.__wrapped__(
                    "act-new", "url", "https://h.example.com/x", secret=False, dry_run=False, yes=True
                ),
            ),
            "watch edit": (_crud, lambda: whole("w1", file=None, dry_run=False, yes=True)),
            "watch edit -f": (_crud, lambda: whole("w1", file="watch.yaml", dry_run=False, yes=True)),
        }
        for name, (module, run) in runs.items():
            with self.subTest(command=name):
                self._refused(module, run)


if __name__ == "__main__":
    unittest.main()
