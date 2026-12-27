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
        resume("FID", from_=None, yes=False)
        ac.api.feed.set_active.assert_called_once_with("FID", is_active=True)

    @mock.patch("openmagpie.commands.watch._lifecycle.console")
    @mock.patch("openmagpie.commands.watch._lifecycle.app_ctx")
    def test_watch_pause_then_start(self, app_ctx, _console) -> None:
        from openmagpie.commands.watch._lifecycle import pause, start

        ac = mock.Mock()
        app_ctx.return_value = ac
        pause("WID")
        ac.api.watch.set_active.assert_called_once_with("WID", is_active=False)
        start("WID", occurred_since=None, dry_run=False, yes=False)
        self.assertEqual(ac.api.watch.change.call_args.args, ("WID", WatchChangeInput(is_active=True)))
        start("WID", occurred_since="2h", dry_run=False, yes=True)
        self.assertEqual(
            ac.api.watch.change.call_args.args, ("WID", WatchChangeInput(is_active=True, occurred_since="2h"))
        )

    @mock.patch("openmagpie.commands.watch._lifecycle.console")
    @mock.patch("openmagpie.commands.watch._lifecycle.app_ctx")
    def test_watch_start_says_what_it_queued(self, app_ctx, console) -> None:
        from openmagpie.commands.watch._lifecycle import start

        app_ctx.return_value.api.watch.change.return_value = _answer(backfill_id="BID")
        start("WID", occurred_since="2h", dry_run=False, yes=True)
        console.log.assert_called_once_with("Check progress:  magpie backfill status BID")
        console.warn.assert_not_called()

    @mock.patch("openmagpie.commands.watch._lifecycle.console")
    @mock.patch("openmagpie.commands.watch._lifecycle.app_ctx")
    def test_watch_start_on_an_older_server_says_nothing_was_queued(self, app_ctx, console) -> None:
        # An older server ignores occurred_since: no backfill_id in its answer.
        from openmagpie.commands.watch._lifecycle import start

        app_ctx.return_value.api.watch.change.return_value = _answer(backfill_id=None)
        with self.assertRaises(typer.Exit) as raised:
            start("WID", occurred_since="2h", dry_run=False, yes=True)
        self.assertEqual(raised.exception.exit_code, 1)
        self.assertIn("didn't queue", console.warn.call_args.args[0])
        self.assertIn("--occurred-since 2h", console.warn.call_args.args[0])
        console.log.assert_not_called()

    @mock.patch("openmagpie.commands.watch._lifecycle.app_ctx")
    def test_watch_start_refuses_a_bad_occurred_since_as_a_field_error(self, app_ctx) -> None:
        from openmagpie.commands.watch._lifecycle import start

        with mock.patch("openmagpie.commands._shared.errors.console") as console, self.assertRaises(typer.Exit):
            start.__wrapped__("WID", occurred_since="2w", dry_run=False, yes=True)
        printed = [c.args[0] for c in console.error.call_args_list]
        self.assertEqual(printed, ["Validation error:", "  occurred_since: Choose up to 24 hours."])
        app_ctx.return_value.api.watch.change.assert_not_called()

    @mock.patch("openmagpie.commands.watch._lifecycle.sys.stdin")
    @mock.patch("openmagpie.commands.watch._lifecycle.console")
    @mock.patch("openmagpie.commands.watch._lifecycle.app_ctx")
    def test_watch_start_with_earlier_items_piped_needs_yes(self, app_ctx, console, stdin) -> None:
        from openmagpie.commands.watch._lifecycle import start

        stdin.isatty.return_value = False
        with self.assertRaises(typer.Exit) as raised:
            start("WID", occurred_since="2h", dry_run=False, yes=False)
        self.assertEqual(raised.exception.exit_code, 1)
        self.assertIn("--yes", console.warn.call_args.args[0])
        app_ctx.return_value.api.watch.change.assert_not_called()
        app_ctx.return_value.api.watch.preview_backfill.assert_not_called()

    def _ask(self, app_ctx) -> mock.Mock:
        api = app_ctx.return_value.api.watch
        api.get.return_value = mock.Mock(actions=[mock.Mock(id="A1")])
        api.get.return_value.name = "w"
        api.preview_backfill.return_value = mock.Mock(dry_run=True, would_enqueue=3)
        api.change.return_value = _answer(backfill_id="BID")
        return api

    @mock.patch("openmagpie.commands.watch._lifecycle.typer.confirm", return_value=False)
    @mock.patch("openmagpie.commands.watch._lifecycle.sys.stdin")
    @mock.patch("openmagpie.commands.watch._lifecycle.console")
    @mock.patch("openmagpie.commands.watch._lifecycle.app_ctx")
    def test_watch_start_with_earlier_items_shows_the_count_and_a_no_sends_nothing(
        self, app_ctx, console, stdin, confirm
    ) -> None:
        from openmagpie.commands.watch._lifecycle import start

        stdin.isatty.return_value = True
        api = self._ask(app_ctx)
        with self.assertRaises(typer.Exit) as raised:
            start("WID", occurred_since="2h", dry_run=False, yes=False)
        self.assertEqual(raised.exception.exit_code, 1)
        api.preview_backfill.assert_called_once_with("A1", replace=False, windows={"occurred_since": "2h"})
        console.log.assert_called_once_with("Its first step would run on 3 items from the last 2h.")
        self.assertEqual(confirm.call_args.args, ("Start w and queue them?",))
        api.change.assert_not_called()

    @mock.patch("openmagpie.commands.watch._lifecycle.typer.confirm", return_value=True)
    @mock.patch("openmagpie.commands.watch._lifecycle.sys.stdin")
    @mock.patch("openmagpie.commands.watch._lifecycle.console")
    @mock.patch("openmagpie.commands.watch._lifecycle.app_ctx")
    def test_watch_start_with_earlier_items_starts_on_a_yes(self, app_ctx, _console, stdin, _confirm) -> None:
        from openmagpie.commands.watch._lifecycle import start

        stdin.isatty.return_value = True
        api = self._ask(app_ctx)
        start("WID", occurred_since="2h", dry_run=False, yes=False)
        self.assertEqual(api.change.call_args.args, ("WID", WatchChangeInput(is_active=True, occurred_since="2h")))

    @mock.patch("openmagpie.commands.watch._lifecycle.console")
    @mock.patch("openmagpie.commands.watch._lifecycle.app_ctx")
    def test_watch_start_dry_run_shows_the_count_and_starts_nothing(self, app_ctx, console) -> None:
        from openmagpie.commands.watch._lifecycle import start

        api = self._ask(app_ctx)
        start("WID", occurred_since="2h", dry_run=True, yes=False)
        api.preview_backfill.assert_called_once_with("A1", replace=False, windows={"occurred_since": "2h"})
        self.assertEqual(
            [c.args[0] for c in console.log.call_args_list],
            ["Its first step would run on 3 items from the last 2h.", "Dry run only. Nothing was started or queued."],
        )
        api.change.assert_not_called()

    @mock.patch("openmagpie.commands.watch._lifecycle.app_ctx")
    def test_watch_start_dry_run_needs_occurred_since(self, app_ctx) -> None:
        from openmagpie.commands.watch._lifecycle import start

        with self.assertRaises(typer.BadParameter):
            start("WID", occurred_since=None, dry_run=True, yes=False)
        app_ctx.return_value.api.watch.change.assert_not_called()

    def test_watch_start_sends_occurred_since_only_when_given(self) -> None:
        from openmagpie.api.watch import WatchApi

        http = mock.Mock()
        http.patch.return_value = _answer(backfill_id=None).model_dump(mode="json")
        api = WatchApi(http)
        api.change("WID", WatchChangeInput(is_active=True))
        self.assertEqual(http.patch.call_args.kwargs["json_body"], {"is_active": True})
        answer = api.change("WID", WatchChangeInput(is_active=True, occurred_since="2h"))
        self.assertEqual(http.patch.call_args.kwargs["json_body"], {"is_active": True, "occurred_since": "2h"})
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


class FeedResumeFromTests(unittest.TestCase):
    """`feed resume --from`: resume and move every source in one write, asked first."""

    def _feed(self, app_ctx) -> mock.Mock:
        api = app_ctx.return_value.api.feed
        api.get.return_value = mock.Mock(source_count=2)
        api.get.return_value.name = "f"
        api.seek_sources.return_value = mock.Mock(advanced=0, rewound=2, unchanged=0, source_count=2, to=None)
        return api

    @mock.patch("openmagpie.commands.feed._lifecycle.sys.stdin")
    @mock.patch("openmagpie.commands.feed._lifecycle.console")
    @mock.patch("openmagpie.commands.feed._lifecycle.app_ctx")
    def test_piped_needs_yes(self, app_ctx, console, stdin) -> None:
        from openmagpie.commands.feed._lifecycle import resume

        stdin.isatty.return_value = False
        api = self._feed(app_ctx)
        with self.assertRaises(typer.Exit) as raised:
            resume("FID", from_="2d", yes=False)
        self.assertEqual(raised.exception.exit_code, 1)
        self.assertIn("--yes", console.warn.call_args.args[0])
        api.seek_sources.assert_not_called()
        api.set_active.assert_not_called()

    @mock.patch("openmagpie.commands.feed._lifecycle.typer.confirm", return_value=False)
    @mock.patch("openmagpie.commands.feed._lifecycle.sys.stdin")
    @mock.patch("openmagpie.commands.feed._lifecycle.console")
    @mock.patch("openmagpie.commands.feed._lifecycle.app_ctx")
    def test_a_no_sends_nothing(self, app_ctx, _console, stdin, confirm) -> None:
        from openmagpie.commands.feed._lifecycle import resume

        stdin.isatty.return_value = True
        api = self._feed(app_ctx)
        with self.assertRaises(typer.Exit):
            resume("FID", from_="2d", yes=False)
        self.assertEqual(confirm.call_args.args, ("Resume f and move its 2 sources to 2d?",))
        api.seek_sources.assert_not_called()

    @mock.patch("openmagpie.commands.feed._lifecycle.typer.confirm", return_value=True)
    @mock.patch("openmagpie.commands.feed._lifecycle.sys.stdin")
    @mock.patch("openmagpie.commands.feed._lifecycle.console")
    @mock.patch("openmagpie.commands.feed._lifecycle.app_ctx")
    def test_a_yes_resumes_and_moves_in_one_write(self, app_ctx, console, stdin, _confirm) -> None:
        from openmagpie.commands.feed._lifecycle import resume

        stdin.isatty.return_value = True
        api = self._feed(app_ctx)
        resume("FID", from_="2d", yes=False)
        api.seek_sources.assert_called_once_with("FID", to="2d", dry_run=False, resume=True)
        api.set_active.assert_not_called()
        self.assertIn("Resumed feed FID; moved 2 of 2 source(s)", console.success.call_args.args[0])

    @mock.patch("openmagpie.commands.feed._lifecycle.console")
    @mock.patch("openmagpie.commands.feed._lifecycle.app_ctx")
    def test_yes_skips_the_prompt(self, app_ctx, _console) -> None:
        from openmagpie.commands.feed._lifecycle import resume

        api = self._feed(app_ctx)
        resume("FID", from_="2d", yes=True)
        api.get.assert_not_called()
        api.seek_sources.assert_called_once_with("FID", to="2d", dry_run=False, resume=True)

    @mock.patch("openmagpie.commands.feed._lifecycle.app_ctx")
    def test_a_bad_time_is_refused_locally(self, app_ctx) -> None:
        from openmagpie.commands.feed._lifecycle import resume

        with self.assertRaises(typer.BadParameter):
            resume("FID", from_="soon", yes=True)
        app_ctx.return_value.api.feed.seek_sources.assert_not_called()

    def test_the_api_sends_resume_only_when_set(self) -> None:
        from openmagpie.api.feed import FeedApi

        http = mock.Mock()
        http.post.return_value = {
            "advanced": 0,
            "rewound": 1,
            "unchanged": 0,
            "source_count": 1,
            "to": "2026-01-01T00:00:00Z",
            "dry_run": False,
        }
        api = FeedApi(http)
        api.seek_sources("FID", to="2d", dry_run=False)
        self.assertEqual(http.post.call_args.kwargs["json_body"], {"to": "2d", "dry_run": False})
        api.seek_sources("FID", to="2d", dry_run=False, resume=True)
        self.assertEqual(http.post.call_args.kwargs["json_body"], {"to": "2d", "dry_run": False, "resume": True})
