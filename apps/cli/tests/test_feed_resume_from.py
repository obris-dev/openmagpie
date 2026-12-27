"""`magpie feed resume --from`: resume a feed and move every source to a
time in one write (`FeedChangeInput`), asked first."""

from __future__ import annotations

import unittest
from datetime import UTC, datetime
from unittest import mock

import typer

from openmagpie.commands._shared import _ts
from openmagpie_schema.feed_change import FeedChangeInput

RESYNCED_TO = datetime(2026, 12, 25, tzinfo=UTC)


class FeedResumeFromTests(unittest.TestCase):
    """`feed resume --from`: resume and move every source in one write, asked first."""

    def _feed(self, app_ctx) -> mock.Mock:
        api = app_ctx.return_value.api.feed
        api.get.return_value = mock.Mock(source_count=2, is_active=False)
        api.get.return_value.name = "f"
        api.change.return_value = mock.Mock(id="FID", resynced_to=RESYNCED_TO)
        api.change.return_value.name = "f"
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
        api.get.assert_not_called()
        api.change.assert_not_called()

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
        api.get.assert_called_once_with("FID", with_sources=False)
        api.change.assert_not_called()

    @mock.patch("openmagpie.commands.feed._lifecycle.typer.confirm", return_value=True)
    @mock.patch("openmagpie.commands.feed._lifecycle.sys.stdin")
    @mock.patch("openmagpie.commands.feed._lifecycle.console")
    @mock.patch("openmagpie.commands.feed._lifecycle.app_ctx")
    def test_a_yes_resumes_and_moves_in_one_write(self, app_ctx, console, stdin, _confirm) -> None:
        from openmagpie.commands.feed._lifecycle import resume

        stdin.isatty.return_value = True
        api = self._feed(app_ctx)
        resume("FID", from_="2d", yes=False)
        api.change.assert_called_once_with("FID", FeedChangeInput(is_active=True, resync_from="2d"))
        # The time the server moved them to, not the value typed.
        self.assertEqual(
            console.success.call_args.args[0],
            f"Feed f (FID) is running; its sources collect again from {_ts(RESYNCED_TO)}.",
        )

    @mock.patch("openmagpie.commands.feed._lifecycle.console")
    @mock.patch("openmagpie.commands.feed._lifecycle.app_ctx")
    def test_an_older_server_that_didnt_resync_is_said(self, app_ctx, console) -> None:
        from openmagpie.commands.feed._lifecycle import resume

        api = self._feed(app_ctx)
        api.change.return_value.resynced_to = None
        with self.assertRaises(typer.Exit) as raised:
            resume("FID", from_="2d", yes=True)
        self.assertEqual(raised.exception.exit_code, 1)
        self.assertIn("its sources weren't moved", console.warn.call_args.args[0])
        self.assertNotIn("server", console.warn.call_args.args[0])
        self.assertIn("magpie feed source seek --feed FID --to 2d", console.warn.call_args.args[0])
        console.success.assert_not_called()

    @mock.patch("openmagpie.commands.feed._lifecycle.console")
    @mock.patch("openmagpie.commands.feed._lifecycle.app_ctx")
    def test_yes_skips_the_prompt(self, app_ctx, _console) -> None:
        from openmagpie.commands.feed._lifecycle import resume

        api = self._feed(app_ctx)
        resume("FID", from_="2d", yes=True)
        api.get.assert_not_called()
        api.change.assert_called_once_with("FID", FeedChangeInput(is_active=True, resync_from="2d"))

    @mock.patch("openmagpie.commands.feed._lifecycle.app_ctx")
    def test_a_bad_time_is_refused_locally(self, app_ctx) -> None:
        from openmagpie.commands.feed._lifecycle import resume

        with self.assertRaises(typer.BadParameter):
            resume("FID", from_="soon", yes=True)
        app_ctx.return_value.api.feed.change.assert_not_called()

    @mock.patch("openmagpie.commands.feed._lifecycle.typer.confirm", return_value=False)
    @mock.patch("openmagpie.commands.feed._lifecycle.sys.stdin")
    @mock.patch("openmagpie.commands.feed._lifecycle.console")
    @mock.patch("openmagpie.commands.feed._lifecycle.app_ctx")
    def test_a_running_feed_is_asked_to_move_not_resume(self, app_ctx, _console, stdin, confirm) -> None:
        from openmagpie.commands.feed._lifecycle import resume

        stdin.isatty.return_value = True
        api = self._feed(app_ctx)
        api.get.return_value.is_active = True
        with self.assertRaises(typer.Exit):
            resume("FID", from_="2d", yes=False)
        self.assertEqual(confirm.call_args.args, ("Move f's 2 sources to 2d?",))

    @mock.patch("openmagpie.commands.feed._lifecycle.app_ctx")
    def test_a_refused_time_is_said_under_from(self, app_ctx) -> None:
        from openmagpie.commands.feed._lifecycle import resume
        from openmagpie.http import ApiError

        api = self._feed(app_ctx)
        words = "That's further back than this feed keeps (30 day(s), to 2026-11-27T00:00:00+00:00). Pick a later time, or oldest."
        api.change.side_effect = ApiError(400, {"resync_from": [words]})
        with self.assertRaises(typer.BadParameter) as raised:
            resume("FID", from_="31d", yes=True)
        self.assertEqual((raised.exception.param_hint, raised.exception.message), ("--from", words))

    @mock.patch("openmagpie.commands.feed._lifecycle.app_ctx")
    def test_other_api_errors_pass_through(self, app_ctx) -> None:
        from openmagpie.commands.feed._lifecycle import resume
        from openmagpie.http import ApiError

        api = self._feed(app_ctx)
        # Not about the time, or not the list a refusal is: the shared handler's.
        for body in ({"detail": "This kind of feed has no sources."}, {"resync_from": "That's in the future."}):
            with self.subTest(body=body):
                api.change.side_effect = ApiError(400, body)
                with self.assertRaises(ApiError):
                    resume.__wrapped__("FID", from_="2d", yes=True)

    @mock.patch("openmagpie.commands.feed._lifecycle.app_ctx")
    def test_a_value_the_contract_refuses_is_said_under_from(self, app_ctx) -> None:
        from openmagpie.commands.feed._lifecycle import resume

        api = self._feed(app_ctx)
        with self.assertRaises(typer.BadParameter) as raised:
            resume("FID", from_="0" * 70 + "2d", yes=True)
        self.assertEqual(raised.exception.param_hint, "--from")
        api.change.assert_not_called()

    def test_the_api_sends_resync_from_only_when_set(self) -> None:
        from openmagpie.api.feed import FeedApi

        http = mock.Mock()
        http.patch.return_value = {
            "id": "FID",
            "name": "f",
            "kind": "curated",
            "is_active": True,
            "poll_interval_seconds": 300,
            "user_id": "U",
            "resynced_to": "2026-12-25T00:00:00Z",
        }
        http.get.return_value = http.patch.return_value
        api = FeedApi(http)
        api.get("FID", with_sources=False)
        self.assertEqual(http.get.call_args.kwargs["params"], {"sources": "none"})
        api.set_active("FID", is_active=True)
        self.assertEqual(http.patch.call_args.kwargs["json_body"], {"is_active": True})
        # The answer without its source rows: pause and resume read none of them.
        self.assertEqual(http.patch.call_args.kwargs["params"], {"sources": "none"})
        answer = api.change("FID", FeedChangeInput(is_active=True, resync_from="2d"))
        self.assertEqual(http.patch.call_args.kwargs["json_body"], {"is_active": True, "resync_from": "2d"})
        self.assertEqual(answer.resynced_to, RESYNCED_TO)


if __name__ == "__main__":
    unittest.main()
