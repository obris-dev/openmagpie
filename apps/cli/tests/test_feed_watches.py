"""Unit tests for the scoped watch lists in the CLI: `watch list --feed` and
`--webhook`, the watch count on `feed list` / `feed get`, and the hint on a
refused `feed delete`.

Stdlib unittest. Run with:
  uv run --package openmagpie python -m unittest discover -s apps/cli/tests
"""

from __future__ import annotations

import json
import unittest
from unittest import mock

import typer

from openmagpie import routes
from openmagpie.http import ApiError
from openmagpie_schema.feed import FeedListItem, FeedView

FEED = {"id": "FID", "user_id": "UID", "name": "f", "kind": "curated", "poll_interval_seconds": 300, "is_active": True}


class WatchListByFeedTests(unittest.TestCase):
    def test_reads_the_feeds_own_route(self) -> None:
        from openmagpie.api.watch import WatchApi

        http = mock.Mock()
        http.get.return_value = {"items": [], "next_cursor": None}
        WatchApi(http).list(feed_id="FID", limit=5)
        http.get.assert_called_once_with(routes.feeds.watches("FID"), params={"limit": 5})

    def test_without_a_feed_reads_every_watch(self) -> None:
        from openmagpie.api.watch import WatchApi

        http = mock.Mock()
        http.get.return_value = {"items": [], "next_cursor": None}
        WatchApi(http).list()
        http.get.assert_called_once_with(routes.watches.collection, params=None)

    @mock.patch("openmagpie.commands.watch._list.console")
    @mock.patch("openmagpie.commands.watch._list.app_ctx")
    def test_an_older_server_says_it_cant_yet(self, app_ctx, console) -> None:
        from openmagpie.commands.watch._list import _FEED, _list_page

        api = app_ctx.return_value.api
        api.watch.list.side_effect = ApiError(404, {"detail": "Not found."})
        with self.assertRaises(typer.Exit):
            _list_page(after=None, limit=None, scoped=(_FEED, "FID"))
        api.feed.get.assert_called_once_with("FID")
        self.assertIn("Upgrade the server", console.error.call_args.args[0])

    @mock.patch("openmagpie.commands.watch._list.app_ctx")
    def test_a_missing_feed_keeps_the_servers_answer(self, app_ctx) -> None:
        from openmagpie.commands.watch._list import _FEED, _list_page

        api = app_ctx.return_value.api
        api.watch.list.side_effect = ApiError(404, {"detail": "Not found."})
        api.feed.get.side_effect = ApiError(404, {"detail": "Feed not found."})
        with self.assertRaises(ApiError) as caught:
            _list_page(after=None, limit=None, scoped=(_FEED, "NOPE"))
        self.assertEqual(caught.exception.body, {"detail": "Feed not found."})


class WatchListByWebhookTests(unittest.TestCase):
    def test_reads_the_webhooks_own_route(self) -> None:
        from openmagpie.api.watch import WatchApi

        http = mock.Mock()
        http.get.return_value = {"items": [], "next_cursor": None}
        WatchApi(http).list(webhook_id="WID", limit=5)
        http.get.assert_called_once_with(routes.webhooks.watches("WID"), params={"limit": 5})
        # An empty id is still a scope (the server's 404), never every watch.
        WatchApi(http).list(webhook_id="")
        self.assertEqual(http.get.call_args.args[0], routes.webhooks.watches(""))

    @mock.patch("openmagpie.commands.watch._list.console")
    @mock.patch("openmagpie.commands.watch._list.app_ctx")
    def test_an_older_server_says_it_cant_yet(self, app_ctx, console) -> None:
        from openmagpie.commands.watch._list import _WEBHOOK, _list_page

        api = app_ctx.return_value.api
        api.watch.list.side_effect = ApiError(404, {"detail": "Not found."})
        with self.assertRaises(typer.Exit):
            _list_page(after=None, limit=None, scoped=(_WEBHOOK, "WID"))
        api.webhook.get.assert_called_once_with("WID")
        self.assertEqual(
            console.error.call_args.args[0],
            "This server can't list a webhook's watches yet. Upgrade the server to use --webhook.",
        )

    @mock.patch("openmagpie.commands.watch._list.app_ctx")
    def test_a_missing_webhook_keeps_the_servers_answer(self, app_ctx) -> None:
        from openmagpie.commands.watch._list import _WEBHOOK, _list_page

        api = app_ctx.return_value.api
        api.watch.list.side_effect = ApiError(404, {"detail": "Not found."})
        api.webhook.get.side_effect = ApiError(404, {"detail": "Webhook not found."})
        with self.assertRaises(ApiError) as caught:
            _list_page(after=None, limit=None, scoped=(_WEBHOOK, "NOPE"))
        self.assertEqual(caught.exception.body, {"detail": "Webhook not found."})

    @mock.patch("openmagpie.commands._shared.errors.console")
    def test_feed_and_webhook_together_are_refused(self, console) -> None:
        from openmagpie.commands.watch._list import list_

        with self.assertRaises(typer.Exit):
            list_.__wrapped__(
                feed="FID",
                webhook="WID",
                signal=None,
                connection=None,
                after=None,
                limit=None,
                columns=None,
                transpose=False,
                print_columns=False,
                jsonl=False,
                output=None,
            )
        console.error.assert_called_once_with("Give only one of --feed, --webhook, --signal or --connection.")

    @mock.patch("openmagpie.commands.watch._list.app_ctx")
    @mock.patch("openmagpie.commands._shared.errors.console")
    def test_an_empty_id_is_refused_rather_than_listing_every_watch(self, console, app_ctx) -> None:
        from openmagpie.commands.watch._list import list_

        cases = (
            (
                {"feed": "", "webhook": None, "signal": None, "connection": None},
                "--feed needs an id: leave it out to list every watch.",
            ),
            (
                {"feed": None, "webhook": "", "signal": None, "connection": None},
                "--webhook needs an id: leave it out to list every watch.",
            ),
            (
                {"feed": None, "webhook": None, "signal": "", "connection": None},
                "--signal needs an id: leave it out to list every watch.",
            ),
            (
                {"feed": None, "webhook": None, "signal": None, "connection": ""},
                "--connection needs an id: leave it out to list every watch.",
            ),
            (
                {"feed": None, "webhook": "WID", "signal": None, "connection": "CID"},
                "Give only one of --feed, --webhook, --signal or --connection.",
            ),
            # Both given, one empty: still both.
            (
                {"feed": "", "webhook": "WID", "signal": None, "connection": None},
                "Give only one of --feed, --webhook, --signal or --connection.",
            ),
            (
                {"feed": None, "webhook": "WID", "signal": "SID", "connection": None},
                "Give only one of --feed, --webhook, --signal or --connection.",
            ),
        )
        for scope, refusal in cases:
            with self.subTest(**scope), self.assertRaises(typer.Exit):
                list_.__wrapped__(
                    **scope,
                    after=None,
                    limit=None,
                    columns=None,
                    transpose=False,
                    print_columns=False,
                    jsonl=False,
                    output=None,
                )
            console.error.assert_called_with(refusal)
        app_ctx.assert_not_called()


class WatchListBySignalTests(unittest.TestCase):
    def test_reads_the_signals_own_route(self) -> None:
        from openmagpie.api.watch import WatchApi

        http = mock.Mock()
        http.get.return_value = {"items": [], "next_cursor": None}
        WatchApi(http).list(signal_id="SID", limit=5)
        http.get.assert_called_once_with(routes.openbower_signals.watches("SID"), params={"limit": 5})

    @mock.patch("openmagpie.commands.watch._list.console")
    @mock.patch("openmagpie.commands.watch._list.app_ctx")
    def test_an_older_server_says_it_cant_yet_and_a_missing_signal_keeps_its_answer(self, app_ctx, console) -> None:
        from openmagpie.commands.watch._list import _SIGNAL, _list_page

        api = app_ctx.return_value.api
        api.watch.list.side_effect = ApiError(404, {"detail": "Not found."})
        with self.assertRaises(typer.Exit):
            _list_page(after=None, limit=None, scoped=(_SIGNAL, "SID"))
        api.openbower_signal.get.assert_called_once_with("SID")
        self.assertEqual(
            console.error.call_args.args[0],
            "This server can't list a signal's watches yet. Upgrade the server to use --signal.",
        )
        api.openbower_signal.get.side_effect = ApiError(404, {"detail": "Signal not found."})
        with self.assertRaises(ApiError) as caught:
            _list_page(after=None, limit=None, scoped=(_SIGNAL, "NOPE"))
        self.assertEqual(caught.exception.body, {"detail": "Signal not found."})


class WatchListByConnectionTests(unittest.TestCase):
    def test_reads_the_connections_own_route(self) -> None:
        from openmagpie.api.watch import WatchApi

        http = mock.Mock()
        http.get.return_value = {"items": [], "next_cursor": None}
        WatchApi(http).list(connection_id="CID", limit=5)
        http.get.assert_called_once_with(routes.connections.watches("CID"), params={"limit": 5})

    @mock.patch("openmagpie.commands.watch._list.console")
    @mock.patch("openmagpie.commands.watch._list.app_ctx")
    def test_the_servers_404_stands(self, app_ctx, console) -> None:
        from openmagpie.commands.watch._list import _CONNECTION, _list_page

        api = app_ctx.return_value.api
        api.watch.list.side_effect = ApiError(404, {"detail": "Not found."})
        # FAILS (an "Upgrade the server" exit) if an OpenBower or missing id is blamed on the server.
        with self.assertRaises(ApiError):
            _list_page(after=None, limit=None, scoped=(_CONNECTION, "CID"))
        api.connection.get.assert_not_called()
        console.error.assert_not_called()


class FeedWatchCountTests(unittest.TestCase):
    def test_a_row_carries_its_watch_count(self) -> None:
        from openmagpie.commands.feed._render import _feed_record

        row = FeedListItem.model_validate({**FEED, "source_count": 1, "watch_count": 3})
        self.assertEqual(_feed_record(row)["watch_count"], 3)

    def test_an_older_server_shows_no_count_not_zero(self) -> None:
        from openmagpie.commands.feed._render import _feed_record

        row = FeedListItem.model_validate({**FEED, "source_count": 1})
        self.assertNotIn("watch_count", _feed_record(row))

    @mock.patch("openmagpie.commands.feed._crud.app_ctx")
    def test_get_jsonl_has_no_count_from_an_older_server(self, app_ctx) -> None:
        from openmagpie.commands.feed._crud import get

        for body, expected in (({"watch_count": 2}, 2), ({}, None)):
            with self.subTest(body=body):
                app_ctx.return_value.api.feed.get.return_value = FeedView.model_validate({**FEED, **body})
                with mock.patch("openmagpie.commands._shared.output.typer.echo") as echo:
                    get("FID", jsonl=True, output=None)
                self.assertEqual(json.loads(echo.call_args.args[0]).get("watch_count"), expected)


class FeedDeleteRefusalTests(unittest.TestCase):
    @mock.patch("openmagpie.commands._shared.in_use.console")
    @mock.patch("openmagpie.commands.feed._crud.app_ctx")
    def test_in_use_points_at_the_watch_list(self, app_ctx, console) -> None:
        from openmagpie.commands.feed._crud import delete

        api = app_ctx.return_value.api
        api.feed.delete.side_effect = ApiError(
            409, {"error": "feed_in_use", "detail": "Used by 7 watches (a, b and 5 more).", "watch_count": 7}
        )
        with self.assertRaises(typer.Exit):
            delete("FID", yes=True)
        console.error.assert_called_once_with("Used by 7 watches (a, b and 5 more).")
        console.hint.assert_called_once_with("List them: magpie watch list --feed FID")


if __name__ == "__main__":
    unittest.main()
