"""Unit tests for the is_active toggle: `feed pause` / `resume`, `watch pause` / `start`.

Stdlib unittest. Run with:
  uv run --package openmagpie python -m unittest discover -s apps/cli/tests
"""

from __future__ import annotations

import unittest
from unittest import mock

import typer

from openmagpie.api.feed import FeedInput
from openmagpie_schema.watch import WatchChangeInput, WatchChangeResponse


def _answer(*, backfill_id: str | None) -> WatchChangeResponse:
    return WatchChangeResponse(id="WID", name="w", is_active=True, user_id="U", backfill_id=backfill_id)


class FeedInputActiveTests(unittest.TestCase):
    def test_is_active_defaults_true_and_round_trips(self) -> None:
        self.assertTrue(FeedInput(name="t").is_active)  # create stays active unless told otherwise
        self.assertFalse(FeedInput(name="t", is_active=False).is_active)  # create paused


class PauseResumeCommandTests(unittest.TestCase):
    """`pause` / `resume` (a feed) and `pause` / `start` (a watch) send the one-bit
    toggle via set_active (PATCH), not a full edit."""

    @mock.patch("openmagpie.commands.feed._lifecycle.console")
    @mock.patch("openmagpie.commands.feed._lifecycle.app_ctx")
    def test_feed_pause_then_resume(self, app_ctx, _console) -> None:
        from openmagpie.commands.feed._lifecycle import pause, resume

        ac = mock.Mock()
        app_ctx.return_value = ac
        pause("FID")
        ac.api.feed.set_active.assert_called_once_with("FID", is_active=False)
        ac.api.feed.set_active.reset_mock()
        resume("FID")
        ac.api.feed.set_active.assert_called_once_with("FID", is_active=True)

    @mock.patch("openmagpie.commands.watch._lifecycle.console")
    @mock.patch("openmagpie.commands.watch._lifecycle.app_ctx")
    def test_watch_pause_then_start(self, app_ctx, _console) -> None:
        from openmagpie.commands.watch._lifecycle import pause, start

        ac = mock.Mock()
        app_ctx.return_value = ac
        pause("WID")
        ac.api.watch.set_active.assert_called_once_with("WID", is_active=False)
        start("WID", judge_since=None)
        self.assertEqual(ac.api.watch.change.call_args.args, ("WID", WatchChangeInput(is_active=True)))
        start("WID", judge_since="2h")
        self.assertEqual(
            ac.api.watch.change.call_args.args, ("WID", WatchChangeInput(is_active=True, judge_since="2h"))
        )

    @mock.patch("openmagpie.commands.watch._lifecycle.console")
    @mock.patch("openmagpie.commands.watch._lifecycle.app_ctx")
    def test_watch_start_says_what_it_queued(self, app_ctx, console) -> None:
        from openmagpie.commands.watch._lifecycle import start

        app_ctx.return_value.api.watch.change.return_value = _answer(backfill_id="BID")
        start("WID", judge_since="2h")
        console.log.assert_called_once_with("Check progress:  magpie backfill status BID")
        console.warn.assert_not_called()

    @mock.patch("openmagpie.commands.watch._lifecycle.console")
    @mock.patch("openmagpie.commands.watch._lifecycle.app_ctx")
    def test_watch_start_on_an_older_server_says_nothing_was_queued(self, app_ctx, console) -> None:
        # An older server ignores judge_since: no backfill_id in its answer.
        from openmagpie.commands.watch._lifecycle import start

        app_ctx.return_value.api.watch.change.return_value = _answer(backfill_id=None)
        start("WID", judge_since="2h")
        self.assertIn("didn't queue", console.warn.call_args.args[0])
        self.assertIn("--occurred-since 2h", console.warn.call_args.args[0])
        console.log.assert_not_called()

    @mock.patch("openmagpie.commands.watch._lifecycle.app_ctx")
    def test_watch_start_refuses_a_bad_judge_since_as_a_field_error(self, app_ctx) -> None:
        from openmagpie.commands.watch._lifecycle import start

        with mock.patch("openmagpie.commands._shared.errors.console") as console, self.assertRaises(typer.Exit):
            start.__wrapped__("WID", judge_since="2w")
        printed = [c.args[0] for c in console.error.call_args_list]
        self.assertEqual(printed, ["Validation error:", "  judge_since: Choose up to 24 hours."])
        app_ctx.return_value.api.watch.change.assert_not_called()

    def test_watch_start_sends_judge_since_only_when_given(self) -> None:
        from openmagpie.api.watch import WatchApi

        http = mock.Mock()
        http.patch.return_value = _answer(backfill_id=None).model_dump(mode="json")
        api = WatchApi(http)
        api.change("WID", WatchChangeInput(is_active=True))
        self.assertEqual(http.patch.call_args.kwargs["json_body"], {"is_active": True})
        answer = api.change("WID", WatchChangeInput(is_active=True, judge_since="2h"))
        self.assertEqual(http.patch.call_args.kwargs["json_body"], {"is_active": True, "judge_since": "2h"})
        self.assertIsNone(answer.backfill_id)

    def test_watch_resume_still_starts_it_but_is_hidden(self) -> None:
        # `start` was `resume`; the old name stays for scripts, out of the help.
        from openmagpie.commands.watch._apps import watch_app

        by_name = {info.name: info for info in watch_app.registered_commands}
        self.assertFalse(by_name["start"].hidden)
        self.assertTrue(by_name["resume"].hidden)
        self.assertIs(by_name["resume"].callback, by_name["start"].callback)


class ActiveFlipNoteTests(unittest.TestCase):
    """`edit -f` PUTs the whole envelope, and an omitted is_active defaults true, so a
    bare -f file would silently un-pause. _active_flip_note warns on any pause-state flip."""

    def test_no_note_when_state_unchanged(self) -> None:
        from openmagpie.commands._shared import _active_flip_note

        self.assertIsNone(_active_flip_note(current=True, submitted=True, noun="feed", resource_id="FID"))
        self.assertIsNone(_active_flip_note(current=False, submitted=False, noun="feed", resource_id="FID"))

    def test_warns_and_points_at_the_verb_on_flip(self) -> None:
        from openmagpie.commands._shared import _active_flip_note

        resumed = _active_flip_note(current=False, submitted=True, noun="feed", resource_id="FID")
        self.assertIn("magpie feed resume FID", resumed or "")
        paused = _active_flip_note(current=True, submitted=False, noun="watch", resource_id="WID")
        self.assertIn("magpie watch pause WID", paused or "")
        # A watch is started, not resumed: its verb, and the command `watch --help` lists.
        started = _active_flip_note(current=False, submitted=True, noun="watch", resource_id="WID")
        self.assertIn("will start the watch", started or "")
        self.assertIn("magpie watch start WID", started or "")


if __name__ == "__main__":
    unittest.main()
