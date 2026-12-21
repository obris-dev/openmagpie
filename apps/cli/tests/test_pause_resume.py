"""Unit tests for the is_active toggle: `feed pause` / `resume`, `watch pause` / `start`.

Stdlib unittest. Run with:
  uv run --package openmagpie python -m unittest discover -s apps/cli/tests
"""

from __future__ import annotations

import unittest
from unittest import mock

from openmagpie.api.feed import FeedInput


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
        ac.api.watch.set_active.reset_mock()
        start("WID")
        ac.api.watch.set_active.assert_called_once_with("WID", is_active=True)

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
