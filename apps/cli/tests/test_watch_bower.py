"""`magpie watch connect-bower`: the webhook URL never comes from argv, a
new signal goes through the account's OpenBower connection (--new; the old
--api-url says what to run instead), and the connect previews, confirms,
then applies. Stdlib `unittest`; run with:
  uv run --package openmagpie python -m unittest discover -s apps/cli/tests
"""

from __future__ import annotations

import unittest
from typing import Any
from unittest import mock

import typer
from typer.testing import CliRunner

from openmagpie.cli import app
from openmagpie.commands.watch import _bower, _bower_words
from openmagpie_schema.watch import (
    BowerConnectColumn,
    BowerConnectExisting,
    BowerConnectNew,
    BowerConnectResponse,
    build_watch_action_wire,
)

COLUMNS = [BowerConnectColumn(label="Title", type="text", field="title", source="title")]


def _preview() -> BowerConnectResponse:
    return BowerConnectResponse(dry_run=True, signal_name="Mentions", columns=COLUMNS)


def _created() -> BowerConnectResponse:
    action = build_watch_action_wire(
        id="act1", kind="bower", rank=1, config={"signal_id": "sg1", "columns": {"title": "title"}}
    )
    return BowerConnectResponse(
        dry_run=False, external_id="01SIG", signal_id="sg1", signal_name="Mentions", columns=COLUMNS, action=action
    )


WEBHOOK = "https://api.example.io/v1/signals/01SIG/ingest/tok"


class PrintColumnsTests(unittest.TestCase):
    def test_a_column_with_a_key_shows_it_for_a_hand_written_map(self) -> None:
        response = BowerConnectResponse(
            dry_run=True,
            signal_name="",
            columns=[
                BowerConnectColumn(key="c_title", label="Title", type="text", field="title", source="title"),
                BowerConnectColumn(key="c_notes", label="Notes", type="text", field=""),
            ],
            unmatched_fields=["subreddit"],
        )
        with mock.patch.object(_bower_words, "console") as console:
            _bower_words.print_columns("Columns:", response, BowerConnectNew(new_signal=True))
        lines = [c.args[0] for c in console.log.call_args_list]
        # FAILS if the key is left out of the listing.
        self.assertIn("  Title [c_title] (text) <- title", lines)
        self.assertIn("Left blank (no post field matches): Notes [c_notes]", lines)
        self.assertIn("Not sent (no column takes them): subreddit", lines)

    def test_fields_left_out_are_listed(self) -> None:
        columns = [*COLUMNS, BowerConnectColumn(key="c_author", label="Author", type="text", field="")]
        response = BowerConnectResponse(
            dry_run=True, signal_name="Mentions", columns=columns, left_out_fields=["author", "handle"]
        )
        with mock.patch.object(_bower_words, "console") as console:
            _bower_words.print_columns("Columns:", response, BowerConnectNew(new_signal=True, fields=["title"]))
        lines = [c.args[0] for c in console.log.call_args_list]
        self.assertIn("Not sent (left out by --fields): author, handle", lines)
        # FAILS if a column left blank by --fields still says no field matches it.
        self.assertIn("Left blank (no chosen field matches): Author [c_author]", lines)


class ConnectFlowTests(unittest.TestCase):
    def _run(self, **options: Any) -> mock.Mock:
        api = self.api = mock.Mock()
        api.connect_bower.side_effect = lambda watch_id, body, dry_run=False: _preview() if dry_run else _created()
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
        args.update(options)
        stdin = mock.Mock()
        stdin.isatty.return_value = False
        with (
            mock.patch.object(_bower, "app_ctx") as ctx,
            mock.patch.object(_bower.sys, "stdin", stdin),
            mock.patch.object(_bower, "_read_webhook_url", return_value=WEBHOOK) as read_url,
            mock.patch.object(_bower, "console"),
            mock.patch.object(_bower, "_print_action_detail"),
        ):
            ctx.return_value.api.watch = api
            self.read_url = read_url
            _bower.connect_bower.__wrapped__("w1", **args)
        return api

    def test_new_previews_then_connects_with_no_key_in_the_body(self) -> None:
        api = self._run()
        self.assertEqual([c.kwargs.get("dry_run", False) for c in api.connect_bower.call_args_list], [True, False])
        body = api.connect_bower.call_args.args[1]
        self.assertIsInstance(body, BowerConnectNew)
        # FAILS if a key travels with the connect (it's saved once, server-side).
        self.assertNotIn("api_key", body.model_dump())
        self.assertEqual(body.delivery, "instant")

    def test_each_route_shows_its_own_preview(self) -> None:
        for options, start in (({}, "Would create"), ({"webhook_url": True, "new": False}, "Would import")):
            with self.subTest(start=start), mock.patch.object(_bower, "print_columns") as shown:
                self._run(dry_run=True, **options)
            # FAILS if the copy no longer follows the request's route.
            self.assertTrue(shown.call_args.args[0].startswith(start))

    def test_a_dry_run_stops_after_the_preview(self) -> None:
        api = self._run(dry_run=True)
        self.assertEqual(api.connect_bower.call_count, 1)

    def test_fields_reach_the_request_as_a_list(self) -> None:
        body = self._run(fields=" title, url ,").connect_bower.call_args.args[1]
        self.assertEqual(body.fields, ["title", "url"])

    def test_rank_reaches_the_request(self) -> None:
        body = self._run(rank=0).connect_bower.call_args.args[1]
        self.assertEqual(body.rank, 0)

    def test_digest_sets_the_cadence(self) -> None:
        body = self._run(digest=300).connect_bower.call_args.args[1]
        self.assertEqual((body.delivery, body.digest_interval_seconds), ("digest", 300))

    def test_the_request_carries_only_what_was_given(self) -> None:
        from openmagpie.api.watch import WatchApi

        http = mock.Mock()
        http.post.return_value = _created().model_dump(mode="json")
        WatchApi(http).connect_bower("w1", BowerConnectNew(new_signal=True, step_id="act9"))
        sent = http.post.call_args.kwargs["json_body"]
        # FAILS (an instant timing sent unasked, so `--action` resets a digest action) if defaults go out.
        self.assertEqual(sent, {"new_signal": True, "step_id": "act9"})

    def test_the_command_sends_only_what_was_given(self) -> None:
        body = self._run(action="act9").connect_bower.call_args.args[1]
        # FAILS (empty fields, a null rank and blank names sent every time) if the command fills defaults in.
        self.assertEqual(body.model_fields_set, {"new_signal", "step_id"})

    def test_without_digest_no_timing_is_sent_so_an_action_keeps_its_own(self) -> None:
        body = self._run(action="act9").connect_bower.call_args.args[1]
        # FAILS (the server making a digest action instant) if a timing goes out unasked.
        self.assertFalse({"delivery", "digest_interval_seconds"} & body.model_fields_set)
        self.assertEqual(body.model_dump(mode="json", exclude_unset=True).get("delivery"), None)

    def test_a_webhook_url_connects_without_a_key(self) -> None:
        body = self._run(webhook_url=True, new=False).connect_bower.call_args.args[1]
        # FAILS if the existing-signal route drops the URL.
        self.assertEqual(body.webhook_url, WEBHOOK)
        self.assertIsInstance(body, BowerConnectExisting)

    def test_both_routes_or_neither_is_refused_before_reading(self) -> None:
        for options in ({"webhook_url": True}, {"new": False}):
            # A usage error (exit 2), as `feed source seek`'s.
            with self.subTest(options=options), self.assertRaises(typer.BadParameter):
                self._run(**options)
            self.read_url.assert_not_called()
            self.api.connect_bower.assert_not_called()

    def test_the_old_api_url_says_what_to_run_instead(self) -> None:
        with mock.patch.object(_bower, "console") as console, self.assertRaises(typer.Exit):
            _bower.connect_bower.__wrapped__(
                "w1",
                webhook_url=False,
                new=False,
                api_url="https://h.example",
                name="",
                label="",
                fields="",
                digest=None,
                rank=None,
                dry_run=False,
                yes=True,
            )
        # FAILS if the guard is gone: the neither-route refusal names the same command.
        said = [c.args[0] for c in console.error.call_args_list]
        self.assertEqual(said, [_bower._API_URL_GONE.replace("<address>", "https://h.example")])
        # The address given, so the command runs as typed.
        self.assertIn("--url https://h.example`", said[0])

    def test_the_old_api_url_flag_still_parses_and_says_what_to_run(self) -> None:
        # An older script's `--api-url` (hidden now) is read, then refused before any call.
        with mock.patch.object(_bower, "console") as console, mock.patch.object(_bower, "app_ctx") as ctx:
            result = CliRunner().invoke(app, ["watch", "connect-bower", "w1", "--api-url", "https://h.example"])
        self.assertEqual(result.exit_code, 1, result.output)
        said = [c.args[0] for c in console.error.call_args_list]
        self.assertEqual(said, [_bower._API_URL_GONE.replace("<address>", "https://h.example")])
        ctx.assert_not_called()

    def test_name_names_the_saved_signal_on_either_route(self) -> None:
        for options in ({}, {"webhook_url": True, "new": False}):
            with self.subTest(options=options):
                body = self._run(name="Leads", **options).connect_bower.call_args.args[1]
                self.assertEqual(body.name, "Leads")
        # --label, its older flag, still reads.
        self.assertEqual(self._run(label="Old").connect_bower.call_args.args[1].name, "Old")

    def test_action_sends_that_action_to_the_signal_instead_of_adding_one(self) -> None:
        body = self._run(action="act9").connect_bower.call_args.args[1]
        self.assertEqual((body.step_id, body.rank), ("act9", None))
        # A place in the chain means nothing for an action already in it.
        with self.assertRaises(typer.BadParameter):
            self._run(action="act9", rank=0)

    def test_it_says_the_signal_was_saved(self) -> None:
        with mock.patch.object(_bower, "console") as console:
            api = mock.Mock()
            api.connect_bower.side_effect = lambda w, b, dry_run=False: _preview() if dry_run else _created()
            stdin = mock.Mock()
            stdin.isatty.return_value = False
            with (
                mock.patch.object(_bower, "app_ctx") as ctx,
                mock.patch.object(_bower.sys, "stdin", stdin),
                mock.patch.object(_bower, "_print_action_detail") as detail,
                mock.patch.object(_bower, "print_columns"),
            ):
                ctx.return_value.api.watch = api
                _bower.connect_bower.__wrapped__(
                    "w1",
                    webhook_url=False,
                    new=True,
                    api_url="",
                    name="",
                    label="",
                    fields="",
                    digest=None,
                    rank=None,
                    file=None,
                    template=False,
                    output=None,
                    action="",
                    dry_run=False,
                    yes=True,
                )
        console.success.assert_called_once_with("Created signal Mentions (sg1)")
        self.assertEqual(detail.call_args.kwargs["title"], "Added action act1 to it:")

    def _piped(self, **options: Any) -> mock.Mock:
        stdin = mock.Mock()
        stdin.isatty.return_value = False
        # FAILS (rather than hanging) if a piped run reaches the confirm prompt.
        with (
            mock.patch.object(_bower.sys, "stdin", stdin),
            mock.patch.object(_bower.typer, "confirm", side_effect=AssertionError("prompted")),
        ):
            return self._run(**options)

    def test_piped_input_without_yes_refuses_before_reading_or_calling(self) -> None:
        with self.assertRaises(typer.Exit):
            self._piped(yes=False)
        # FAILS if the refusal comes only after the server previewed.
        self.api.connect_bower.assert_not_called()

    def test_piped_input_may_dry_run_or_connect_with_yes(self) -> None:
        self.assertEqual(self._piped(yes=False, dry_run=True).connect_bower.call_count, 1)
        self.assertEqual(self._piped(yes=True).connect_bower.call_count, 2)


class ConnectErrorTests(unittest.TestCase):
    def test_a_bad_webhook_url_reads_as_its_own_message(self) -> None:
        with (
            mock.patch.object(_bower, "_read_webhook_url", return_value="not-a-url"),
            mock.patch("openmagpie.commands._shared.errors.console") as console,
            self.assertRaises(typer.Exit),
        ):
            _bower.connect_bower.__wrapped__(
                "w1",
                webhook_url=True,
                new=False,
                api_url="",
                name="",
                label="",
                fields="",
                digest=None,
                rank=None,
                file=None,
                template=False,
                output=None,
                action="",
                dry_run=True,
                yes=True,
            )
        lines = [c.args[0] for c in console.error.call_args_list]
        self.assertEqual(lines[0], "Connect error:")
        # FAILS if pydantic's "Value error, " prefix reaches the user.
        self.assertTrue(lines[1].startswith("  webhook_url: url must be"), lines)


class OptionRangeTests(unittest.TestCase):
    def test_a_digest_or_rank_out_of_range_is_refused_before_reading(self) -> None:
        runner = CliRunner()
        for args in (["--digest", "0"], ["--digest", "-5"], ["--rank", "-1"]):
            with self.subTest(args=args), mock.patch.object(_bower, "app_ctx") as ctx:
                result = runner.invoke(app, ["watch", "connect-bower", "w1", "--new", *args])
                # FAILS if a bad number is caught only after the server is asked, or not at all.
                self.assertEqual(result.exit_code, 2, result.output)
                ctx.assert_not_called()


if __name__ == "__main__":
    unittest.main()
