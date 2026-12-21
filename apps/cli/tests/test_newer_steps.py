"""A step whose settings this magpie can't read (a newer server's shape): the
watch still reads and the step says so with a hint to upgrade (not that it's
corrupt), and every edit of it is refused, `-f` included, with the same hint. Every `watch`
and `watch action` verb is classified, so a new one is decided on purpose.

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

from openmagpie.commands._shared.upgrade import UPGRADE_HINT
from openmagpie.commands._shared.webhook_auth import AuthChoice
from openmagpie.commands.watch import (
    _action_auth,
    _action_config,
    _action_move,
    _actions,
    _crud,
    _newer_steps,
    _render,
    watch_app,
)
from openmagpie.commands.watch._apps import action_app
from openmagpie_schema.watch import WatchActionMutationResponse, WatchView, watch_action_wire_adapter

NEWER = "This magpie can't read step act-new's settings: they're newer than this version."
REFUSED_STEP = "Can't edit step act-new: this magpie can't read its settings, which are newer than this version."
REFUSED_WATCH = (
    "Can't edit watch w1: this magpie can't read the settings of steps act-new, act-new2, which are newer than "
    "this version."
)
REFUSED_WATCH_ONE = (
    "Can't edit watch w1: this magpie can't read step act-new's settings, which are newer than this version."
)

# Every `watch` and `watch action` verb, as an edit of a step it can't read
# treats it. A verb registered later fails `test_every_verb_is_classified`
# until it's put in one of these.
REFUSED_VERBS = {"action edit", "action auth", "action config", "watch edit"}
NOT_EDITS = {
    # Reads, and a new step's or watch's own settings: nothing of a saved step is replaced.
    "action list",
    "action get",
    "action fields",
    "action inputs",
    "action template",
    "action add",
    "watch list",
    "watch get",
    "watch template",
    "watch create",
    # Send none of a saved step's settings this version read: the server applies them to its own read of the step.
    "action delete",
    "action test",
    "action move",
    "watch delete",
    "watch pause",
    "watch start",
    "watch resume",
    "watch connect-bower",
}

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

    def test_a_body_cant_mark_a_step_it_reads(self) -> None:
        # Only the reader sets it: a body claiming it is ignored.
        step = watch_action_wire_adapter.validate_python({**OWN, "config_unreadable": True})
        self.assertFalse(step.config_unreadable)
        self.assertNotIn("config_unreadable", step.model_dump())


class JsonlTests(unittest.TestCase):
    def test_jsonl_marks_a_step_it_cant_read_and_leaves_the_rest_as_sent(self) -> None:
        watch = _watch(NEWER_STEP, OWN)
        newer, own = json.loads(_newer_steps.watch_json(watch))["actions"]
        self.assertEqual((newer["config"], newer["config_unreadable"]), (None, True))
        self.assertNotIn("config_unreadable", own)
        # A step it reads prints as it always has.
        self.assertEqual(_newer_steps.step_json(watch.actions[1]), watch.actions[1].model_dump_json())
        self.assertTrue(json.loads(_newer_steps.step_json(watch.actions[0]))["config_unreadable"])

    def test_action_list_marks_it_and_says_so_once(self) -> None:
        api = mock.Mock()
        api.watch.list_actions.return_value = _watch(NEWER_STEP, {**NEWER_STEP, "id": "act-new2"}, OWN).actions
        with (
            mock.patch.object(_actions, "app_ctx", return_value=mock.Mock(api=api)),
            mock.patch("openmagpie.console.jsonl") as jsonl,
            mock.patch.object(_newer_steps, "console") as console,
        ):
            _actions.action_list.__wrapped__(
                "w1", columns=None, transpose=False, print_columns=False, jsonl=True, output=None
            )
        rows = [json.loads(line) for line in jsonl.call_args.args[0]]
        self.assertEqual([row.get("config_unreadable") for row in rows], [True, True, None])
        self.assertEqual(console.warn.call_count, 2)
        console.hint.assert_called_once_with(UPGRADE_HINT)


class KindFirstTests(unittest.TestCase):
    def test_auth_on_a_newer_step_of_another_kind_says_the_kind_not_upgrade(self) -> None:
        # Its settings don't read here (a cadence this version doesn't know),
        # but its kind does: upgrading wouldn't give a log step auth.
        newer_log = watch_action_wire_adapter.validate_python(
            {"id": "act-log", "kind": "log", "rank": 0, "config": {"delivery": "fortnightly"}}
        )
        self.assertTrue(newer_log.config_unreadable)
        api = mock.Mock()
        api.watch.get_action.return_value = newer_log
        with (
            mock.patch.object(_action_auth, "app_ctx", return_value=mock.Mock(api=api)),
            mock.patch.object(_action_auth, "_abort", side_effect=typer.Exit(1)) as abort,
            mock.patch.object(_newer_steps, "console") as newer,
            self.assertRaises(typer.Exit),
        ):
            _action_auth.action_auth.__wrapped__(
                "act-log", AuthChoice.BEARER, username=None, header=None, dry_run=False, yes=True
            )
        abort.assert_called_once_with("Action act-log is a log step. Only webhook steps have auth.")
        newer.hint.assert_not_called()
        api.watch.edit_action.assert_not_called()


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
        # Two steps it can't read, so a whole-watch edit names both.
        self.api.watch.get.return_value = _watch(NEWER_STEP, OWN, {**NEWER_STEP, "id": "act-new2", "rank": 2})
        self.api.watch.get_action.return_value = watch_action_wire_adapter.validate_python(NEWER_STEP)
        self.ctx = mock.Mock(api=self.api)

    def _refused(self, module: Any, run: Any, refusal: str) -> None:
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
        console.error.assert_called_once_with(refusal)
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
                self._refused(module, run, REFUSED_WATCH if module is _crud else REFUSED_STEP)


class VerbsTests(unittest.TestCase):
    def test_every_verb_is_classified(self) -> None:
        def names(group: str, app: typer.Typer) -> set[str]:
            named = {cmd.name or getattr(cmd.callback, "__name__", "") for cmd in app.registered_commands}
            return {f"{group} {name.replace('_', '-')}" for name in named}

        # The only group under `watch` is `action`: a new one has its verbs classified here too.
        self.assertEqual([group.name for group in watch_app.registered_groups], ["action"])
        self.assertEqual(action_app.registered_groups, [])
        registered = names("watch", watch_app) | names("action", action_app)
        self.assertFalse(REFUSED_VERBS & NOT_EDITS)
        self.assertEqual(registered, REFUSED_VERBS | NOT_EDITS)

    def test_a_whole_watch_edit_names_the_one_step_it_cant_read(self) -> None:
        api = mock.Mock()
        api.watch.get.return_value = _watch(NEWER_STEP, OWN)
        with (
            mock.patch.object(_crud, "app_ctx", return_value=mock.Mock(api=api)),
            mock.patch.object(_newer_steps, "console") as console,
            self.assertRaises(typer.Exit),
        ):
            _crud.edit.__wrapped__("w1", file=None, dry_run=False, yes=True)
        console.error.assert_called_once_with(REFUSED_WATCH_ONE)
        api.watch.update.assert_not_called()

    def test_a_step_it_cant_read_can_still_be_moved(self) -> None:
        # A move sends no settings, so nothing this version can't see is replaced.
        api = mock.Mock()
        api.watch.move_action.side_effect = lambda _id, rank, *, dry_run: WatchActionMutationResponse.model_validate(
            {"dry_run": dry_run, "action": {**NEWER_STEP, "rank": rank}}
        )
        with (
            mock.patch.object(_action_move, "app_ctx", return_value=mock.Mock(api=api)),
            mock.patch.object(_action_move, "console"),
            mock.patch.object(_actions, "console"),
            mock.patch.object(_actions, "_print_action_detail"),
        ):
            _action_move.action_move.__wrapped__("act-new", rank=1, dry_run=False, yes=True)
        self.assertEqual(
            api.watch.move_action.call_args_list,
            [mock.call("act-new", 1, dry_run=True), mock.call("act-new", 1, dry_run=False)],
        )


if __name__ == "__main__":
    unittest.main()
