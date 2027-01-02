"""`magpie connection` and Slack connections: created with no --url (Slack's
API is preset) and its bot token from a pipe or the prompt (no env var: an
account keeps several), named by the server for its workspace unless
--name; and how to connect one.
Stdlib `unittest`; run with:
  uv run --package openmagpie python -m unittest discover -s apps/cli/tests
"""

from __future__ import annotations

import unittest
from typing import Any
from unittest import mock

import typer

from openmagpie import console as real_console
from openmagpie.commands._shared import in_use
from openmagpie.commands._shared.connections import create_command
from openmagpie.commands.connection import _crud, _delete, _slack
from openmagpie.http.errors import ApiError
from openmagpie_schema.connections import ConnectionKind, ConnectionWire
from openmagpie_schema.slack import SlackChannel, SlackChannelListResponse, SlackUser, SlackUserListResponse

SLACK = ConnectionWire.model_validate(
    {
        "id": "c9",
        "kind": "slack",
        "name": "Acme",
        "settings": {"api_url": "https://slack.com/api", "bot_token": "***"},
        "user_id": "u",
    }
)


def _create(**flags: Any) -> None:
    given: dict[str, Any] = {"url": None, "model": None, "name": None, "reasoning": None}
    given |= {"default": False, "key": False, "dry_run": False, "yes": True}
    _crud.create.__wrapped__(ConnectionKind.SLACK, **(given | flags))


class SlackCreateTests(unittest.TestCase):
    def setUp(self) -> None:
        for target in ("app_ctx", "console"):
            patcher = mock.patch.object(_crud, target)
            patcher.start()
            self.addCleanup(patcher.stop)
        run = mock.patch.object(_crud, "_run_mutation")
        self.run_mutation = run.start()
        self.addCleanup(run.stop)

    def test_it_needs_no_url_and_its_bot_token_is_asked_for(self) -> None:
        with mock.patch.object(_crud, "_read_secret_from", return_value="xoxb-test-token") as read:
            _create()
        body = self.run_mutation.call_args.args[1]
        # FAILS (`--url` required) if a create still needs an address the settings preset.
        settings = {"api_url": "https://slack.com/api", "bot_token": "xoxb-test-token"}
        self.assertEqual((body["kind"], body["settings"]), ("slack", settings))
        # FAILS (one workspace's token sent to another) if Slack's token comes from a shared env var.
        self.assertEqual(read.call_args.args, (None, "Slack bot token"))
        self.assertIsNone(body["name"])

    def test_a_kind_with_no_preset_address_still_needs_url(self) -> None:
        with mock.patch.object(_crud, "_abort", side_effect=typer.Exit(1)) as abort, self.assertRaises(typer.Exit):
            _crud.create.__wrapped__(
                ConnectionKind.OPENBOWER,
                url=None,
                model=None,
                name=None,
                reasoning=None,
                default=False,
                key=False,
                dry_run=False,
                yes=True,
            )
        self.assertEqual(abort.call_args.args[0], "Give its address: --url <address>.")

    def test_how_to_connect_slack_leaves_out_url(self) -> None:
        self.assertEqual(create_command(ConnectionKind.SLACK), "magpie connection create --kind slack")
        self.assertIn("--url <address>", create_command(ConnectionKind.OPENBOWER))


class SlackEditTests(unittest.TestCase):
    def test_an_edit_asks_only_for_the_bot_token_by_its_name(self) -> None:
        with (
            mock.patch.object(_crud, "app_ctx") as ctx,
            mock.patch.object(_crud.sys.stdin, "isatty", return_value=True),
            mock.patch.object(_crud, "_ask") as ask,
            mock.patch.object(_crud, "_read_secret", return_value="") as read_secret,
            mock.patch.object(_crud, "console"),
        ):
            ctx.return_value.api.connection.get.return_value = SLACK
            _crud.edit.__wrapped__(
                "c9",
                url=None,
                key=False,
                model=None,
                name=None,
                reasoning=None,
                no_reasoning=False,
                default=False,
                dry_run=False,
                yes=True,
            )
        read_secret.assert_called_once_with("Slack bot token (Enter keeps the saved one)")
        # FAILS if the edit asks for Slack's preset API address.
        ask.assert_not_called()


class SlackDeleteTests(unittest.TestCase):
    def test_the_confirmation_names_the_bot_token(self) -> None:
        with (
            mock.patch.object(_delete, "app_ctx") as ctx,
            mock.patch.object(_delete.sys.stdin, "isatty", return_value=True),
            mock.patch.object(_delete.typer, "confirm", return_value=False),
            mock.patch.object(_delete, "console") as console,
        ):
            ctx.return_value.api.connection.get.return_value = SLACK
            with self.assertRaises(typer.Exit):
                _delete.delete.__wrapped__("c9", yes=False)
        # FAILS ("saved key") if delete doesn't say the kind's secret.
        self.assertIn("Its saved bot token is deleted.", console.warn.call_args_list[0].args[0])

    def test_one_a_step_posts_through_is_refused_with_where_its_used(self) -> None:
        refused = {"error": "slack_connection_in_use", "detail": "Used in 1 watch (LLM launches). Point ... first."}
        with (
            mock.patch.object(_delete, "app_ctx") as ctx,
            mock.patch.object(in_use, "console") as console,
            mock.patch.object(_delete, "console"),
        ):
            ctx.return_value.api.connection.get.return_value = SLACK
            ctx.return_value.api.connection.delete.side_effect = ApiError(409, refused)
            with self.assertRaises(typer.Exit):
                _delete.delete.__wrapped__("c9", yes=True)
        # FAILS (the raw 409) if only an LLM connection's in-use code is read.
        self.assertEqual(console.error.call_args.args[0], refused["detail"])
        self.assertEqual(console.hint.call_args.args[0], "List them: magpie watch list --connection c9")


class _SlackListCase(unittest.TestCase):
    """Runs one of `connection slack`'s lists (`command`, reading `listing`)."""

    command: Any
    listing: str

    def _list(
        self,
        connection: ConnectionWire,
        listed: SlackChannelListResponse | SlackUserListResponse | None = None,
        *,
        jsonl: bool = False,
        search: str | None = None,
    ) -> mock.Mock:
        with (
            mock.patch.object(_slack, "app_ctx") as ctx,
            mock.patch.object(_slack, "console") as console,
            mock.patch.object(_slack, "_emit_columns_items") as emit,
        ):
            ctx.return_value.api.connection.get.return_value = connection
            setattr(ctx.return_value.api.connection, self.listing, mock.Mock(return_value=listed))
            console.EMPTY = real_console.EMPTY
            try:
                self.command.__wrapped__(
                    connection.id,
                    search=search,
                    columns=None,
                    transpose=False,
                    print_columns=False,
                    jsonl=jsonl,
                    output=None,
                )
            except typer.Exit as exit_:
                console.exit_code = exit_.exit_code
        console.api, console.emit = ctx.return_value.api, emit
        return console

    def _shown(self, console: mock.Mock) -> list[list[str]]:
        given = console.emit.call_args.kwargs
        records = [given["record_of"](item) for item in given["items"]]
        columns = given["default_columns"]
        return [[c.fmt(record[c.path]) if c.fmt else record[c.path] for c in columns] for record in records]


class SlackChannelsTests(_SlackListCase):
    command = staticmethod(_slack.channels)
    listing = "slack_channels"

    def test_it_lists_the_channels_and_says_to_invite_the_app_where_it_isnt(self) -> None:
        listed = SlackChannelListResponse(
            items=[
                SlackChannel(id="C1", name="launches", is_member=True),
                SlackChannel(id="C2", name="brand-alerts", is_private=True),
            ],
            complete=True,
        )
        console = self._list(SLACK, listed)
        self.assertEqual(
            self._shown(console),
            [["C1", "launches", real_console.EMPTY, "yes"], ["C2", "brand-alerts", "yes", "no"]],
        )
        self.assertIn("/invite", console.hint.call_args.args[0])
        console.warn.assert_not_called()
        # Rows for a script carry no hint.
        console = self._list(SLACK, listed, jsonl=True)
        self.assertTrue(console.emit.call_args.kwargs["jsonl"])
        console.hint.assert_not_called()

    def test_a_list_that_isnt_all_of_them_says_so_even_when_empty(self) -> None:
        listed = SlackChannelListResponse(
            items=[SlackChannel(id="C1", name="launches", is_member=True)], complete=False
        )
        console = self._list(SLACK, listed)
        self.assertIn("not every channel", console.warn.call_args.args[0])
        console.hint.assert_not_called()
        console = self._list(SLACK, SlackChannelListResponse(items=[], complete=False))
        self.assertIn("not every channel", console.emit.call_args.kwargs["empty_msg"])
        console = self._list(SLACK, SlackChannelListResponse(items=[], complete=True))
        self.assertIn("invite it", console.emit.call_args.kwargs["empty_msg"])

    def test_another_kind_is_refused_before_any_call(self) -> None:
        llm = SLACK.model_copy(update={"kind": ConnectionKind.LLM, "settings": {}})
        console = self._list(llm)
        self.assertEqual(console.exit_code, 1)
        console.api.connection.slack_channels.assert_not_called()

    def test_a_search_keeps_the_channels_whose_name_has_it_in_any_case(self) -> None:
        listed = SlackChannelListResponse(
            items=[
                SlackChannel(id="C1", name="launches", is_member=True),
                SlackChannel(id="C2", name="brand-alerts"),
            ],
            complete=True,
        )
        console = self._list(SLACK, listed, search=" Launch ")
        self.assertEqual(self._shown(console), [["C1", "launches", real_console.EMPTY, "yes"]])
        # The hint is about the channels shown: the app is in the one match.
        console.hint.assert_not_called()

    def test_a_search_that_matches_nothing_says_so_and_whether_that_was_every_channel(self) -> None:
        listed = SlackChannelListResponse(items=[SlackChannel(id="C1", name="launches")], complete=True)
        console = self._list(SLACK, listed, search="alerts")
        self.assertEqual(self._shown(console), [])
        self.assertEqual(console.emit.call_args.kwargs["empty_msg"], 'No channel\'s name has "alerts".')
        console = self._list(SLACK, listed.model_copy(update={"complete": False}), search="alerts")
        self.assertIn("not every channel", console.emit.call_args.kwargs["empty_msg"])

    def test_a_blank_search_is_refused_before_any_call(self) -> None:
        with self.assertRaises(typer.BadParameter):
            self._list(SLACK, search="  ")


class SlackUsersTests(_SlackListCase):
    """`slack people`: the channel list's shape (the same options), for people."""

    command = staticmethod(_slack.people)
    listing = "slack_users"
    PEOPLE = SlackUserListResponse(
        items=[
            SlackUser(id="U1", name="Ada", real_name="Ada Lovelace", handle="ada"),
            SlackUser(id="U2", name="Grace Hopper", real_name="Grace Hopper", handle="grace"),
            SlackUser(id="U3", name="Lin", real_name="Lin Chen", handle="turingfan"),
        ],
        complete=True,
    )

    def test_it_lists_the_people_by_each_of_their_names(self) -> None:
        console = self._list(SLACK, self.PEOPLE)
        self.assertEqual(
            self._shown(console),
            [
                ["U1", "Ada", "Ada Lovelace", "ada"],
                ["U2", "Grace Hopper", "Grace Hopper", "grace"],
                ["U3", "Lin", "Lin Chen", "turingfan"],
            ],
        )
        console.hint.assert_not_called()
        console.warn.assert_not_called()

    def test_a_list_that_isnt_everyone_says_so_even_when_empty(self) -> None:
        console = self._list(SLACK, SlackUserListResponse(items=[], complete=False))
        self.assertIn("not everyone", console.emit.call_args.kwargs["empty_msg"])
        console = self._list(SLACK, self.PEOPLE.model_copy(update={"complete": False}))
        console.warn.assert_called_once_with(_slack.NOT_EVERYONE)

    def test_another_kind_is_refused_before_any_call(self) -> None:
        llm = SLACK.model_copy(update={"kind": ConnectionKind.LLM, "settings": {}})
        console = self._list(llm)
        self.assertEqual(console.exit_code, 1)
        self.assertIn("has people", console.error.call_args.args[0])
        console.api.connection.slack_users.assert_not_called()

    def test_a_search_keeps_the_people_with_a_name_that_has_it_in_any_case(self) -> None:
        # Any of a person's names: their handle here.
        console = self._list(SLACK, self.PEOPLE, search=" GRACE")
        self.assertEqual([row[0] for row in self._shown(console)], ["U2"])
        console = self._list(SLACK, self.PEOPLE, search="lovelace")
        self.assertEqual([row[0] for row in self._shown(console)], ["U1"])
        # A handle alone: in neither of Lin's other names.
        console = self._list(SLACK, self.PEOPLE, search="TURING")
        self.assertEqual([row[0] for row in self._shown(console)], ["U3"])

    def test_a_search_that_matches_no_one_says_so_and_whether_that_was_everyone(self) -> None:
        console = self._list(SLACK, self.PEOPLE, search="hopperx")
        self.assertEqual(console.emit.call_args.kwargs["empty_msg"], 'No one\'s name has "hopperx".')
        console = self._list(SLACK, self.PEOPLE.model_copy(update={"complete": False}), search="hopperx")
        self.assertIn("not everyone", console.emit.call_args.kwargs["empty_msg"])

    def test_a_blank_search_is_refused_before_any_call(self) -> None:
        with self.assertRaises(typer.BadParameter):
            self._list(SLACK, search="  ")
