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

from openmagpie.commands._shared.connections import create_command
from openmagpie.commands.connection import _crud, _delete
from openmagpie_schema.connections import ConnectionKind, ConnectionWire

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
