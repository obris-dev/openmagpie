"""The names a save keeps for Slack steps' channels
(`SlackChannelNamesOperation`): one `conversations.info` a channel, through
the account's own connection; a channel Slack says is gone is `gone`, and
one it doesn't name, a connection that isn't the account's, and the calls
past the budget are left out, never a failed save."""

from types import SimpleNamespace
from unittest import mock

import httpx
import ulid
from django.test import TestCase

from integrations.slack.operations import channel_names as names_module
from integrations.slack.operations.channel_names import ChannelNames, SlackChannelNamesOperation
from integrations.testing import SLACK_TOKEN, stored_slack_connection
from openmagpie_schema.slack import SLACK_API_URL


def info(name: str) -> httpx.Response:
    return httpx.Response(200, json={"ok": True, "channel": {"id": "C1", "name": name}})


class SlackChannelNamesTests(TestCase):
    def setUp(self) -> None:
        self.account_id = str(ulid.ulid())
        self.connection_id = str(stored_slack_connection(self.account_id).id)

    def _names(self, channels, *answers) -> tuple[ChannelNames, mock.Mock]:
        with (
            mock.patch("integrations.slack.services.client.outbound_block_reason", return_value=None),
            mock.patch("integrations.slack.services.client.guarded_request", side_effect=list(answers)) as call,
        ):
            found = SlackChannelNamesOperation(self.account_id, channels).run()
        return found, call

    def test_each_channel_is_named_by_slack_once(self) -> None:
        one, two = (self.connection_id, "C1"), (self.connection_id, "C2")
        found, call = self._names([one, two, one], info("launches"), info("brand-alerts"))
        self.assertEqual(found.named, {one: "launches", two: "brand-alerts"})
        self.assertEqual(call.call_count, 2)
        self.assertEqual(call.call_args_list[0].args[1], f"{SLACK_API_URL}/conversations.info")
        self.assertEqual(call.call_args_list[0].kwargs["params"], {"channel": "C1"})
        self.assertEqual(call.call_args_list[0].kwargs["headers"]["Authorization"], f"Bearer {SLACK_TOKEN}")

    def test_a_channel_slack_says_is_gone_is_gone_and_one_it_doesnt_answer_for_is_in_neither(self) -> None:
        gone, kept = (self.connection_id, "C1"), (self.connection_id, "C2")
        refused = httpx.Response(200, json={"ok": False, "error": "channel_not_found"})
        found, _ = self._names([gone, kept], refused, info("launches"))
        self.assertEqual((found.named, found.gone), ({kept: "launches"}, frozenset({gone})))
        found, _ = self._names([gone], httpx.ConnectError("down"))
        self.assertEqual((found.named, found.gone), ({}, frozenset()))
        # An archived channel Slack answers `ok`, flagged: gone too.
        archived = httpx.Response(200, json={"ok": True, "channel": {"id": "C1", "name": "old", "is_archived": True}})
        found, _ = self._names([gone], archived)
        self.assertEqual((found.named, found.gone), ({}, frozenset({gone})))
        not_in = httpx.Response(200, json={"ok": False, "error": "not_in_channel"})
        found, _ = self._names([gone], not_in)
        self.assertEqual((found.named, found.gone), ({}, frozenset()))

    def test_a_connection_that_isnt_the_accounts_isnt_called(self) -> None:
        theirs = str(stored_slack_connection(str(ulid.ulid())).id)
        found, call = self._names([(theirs, "C1"), (str(ulid.ulid()), "C2")])
        self.assertEqual((found.named, call.call_count), ({}, 0))

    def test_past_the_budget_the_rest_are_left_out(self) -> None:
        # The operation's own clock, not the process's.
        clock = iter([0, 0, names_module.BUDGET_SECONDS])
        with mock.patch.object(names_module, "time", SimpleNamespace(monotonic=lambda: next(clock))):
            found, call = self._names([(self.connection_id, "C1"), (self.connection_id, "C2")], info("launches"))
        self.assertEqual((found.named, call.call_count), ({(self.connection_id, "C1"): "launches"}, 1))
