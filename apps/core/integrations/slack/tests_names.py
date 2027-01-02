"""The names a save keeps for Slack steps' channels and users
(`SlackNamesOperation`): one `conversations.info` a channel and one
`users.info` a user (by the recipient's kind), through the account's own
connection; a channel Slack says is gone is `gone`, and
one it doesn't name, a connection that isn't the account's, and the calls
past the budget are left out, never a failed save."""

from types import SimpleNamespace
from unittest import mock

import httpx
import ulid
from django.test import TestCase

from integrations.slack.operations import names as names_module
from integrations.slack.operations.names import Recipient, RecipientNames, SlackNamesOperation
from integrations.testing import SLACK_TOKEN, stored_slack_connection
from openmagpie_schema.slack import SLACK_API_URL, SlackRecipientKind


def info(name: str) -> httpx.Response:
    return httpx.Response(200, json={"ok": True, "channel": {"id": "C1", "name": name}})


CHANNEL, USER = SlackRecipientKind.CHANNEL, SlackRecipientKind.USER


def user(**user: object) -> httpx.Response:
    return httpx.Response(200, json={"ok": True, "user": {"id": "U1", "name": "ada", **user}})


class SlackNamesTests(TestCase):
    def setUp(self) -> None:
        self.account_id = str(ulid.ulid())
        self.connection_id = str(stored_slack_connection(self.account_id).id)

    def _to(self, kind: SlackRecipientKind, recipient_id: str) -> Recipient:
        return Recipient(self.connection_id, kind, recipient_id)

    def _names(self, recipients, *answers) -> tuple[RecipientNames, mock.Mock]:
        with (
            mock.patch("integrations.slack.services.client.outbound_block_reason", return_value=None),
            mock.patch("integrations.slack.services.client.guarded_request", side_effect=list(answers)) as call,
        ):
            found = SlackNamesOperation(self.account_id, recipients).run()
        return found, call

    def test_each_channel_is_named_by_slack_once(self) -> None:
        one, two = self._to(CHANNEL, "C1"), self._to(CHANNEL, "C2")
        found, call = self._names([one, two, one], info("launches"), info("brand-alerts"))
        self.assertEqual(found.named, {one: "launches", two: "brand-alerts"})
        self.assertEqual(call.call_count, 2)
        self.assertEqual(call.call_args_list[0].args[1], f"{SLACK_API_URL}/conversations.info")
        self.assertEqual(call.call_args_list[0].kwargs["params"], {"channel": "C1"})
        self.assertEqual(call.call_args_list[0].kwargs["headers"]["Authorization"], f"Bearer {SLACK_TOKEN}")

    def test_a_channel_slack_says_is_gone_is_gone_and_one_it_doesnt_answer_for_is_in_neither(self) -> None:
        gone, kept = self._to(CHANNEL, "C1"), self._to(CHANNEL, "C2")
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

    def test_a_user_is_named_by_users_info_as_people_see_them_beside_a_channel(self) -> None:
        ada, grace, channel = self._to(USER, "U1"), self._to(USER, "W2"), self._to(CHANNEL, "C1")
        found, call = self._names(
            [ada, channel, grace],
            user(profile={"display_name": "Ada", "real_name": "Ada Lovelace"}),
            info("launches"),
            user(id="W2", name="grace", profile={"real_name": "Grace Hopper"}),
        )
        self.assertEqual(found.named, {ada: "Ada", channel: "launches", grace: "Grace Hopper"})
        asked = [(sent.args[1].rsplit("/", 1)[1], sent.kwargs["params"]) for sent in call.call_args_list]
        self.assertEqual(
            asked,
            [("users.info", {"user": "U1"}), ("conversations.info", {"channel": "C1"}), ("users.info", {"user": "W2"})],
        )

    def test_a_user_slack_doesnt_find_or_who_is_deactivated_is_gone(self) -> None:
        ada = self._to(USER, "U1")
        found, _ = self._names([ada], httpx.Response(200, json={"ok": False, "error": "user_not_found"}))
        self.assertEqual((found.named, found.gone), ({}, frozenset({ada})))
        # A deactivated user Slack answers `ok`, flagged: gone too.
        found, _ = self._names([ada], user(deleted=True))
        self.assertEqual((found.named, found.gone), ({}, frozenset({ada})))

    def test_a_connection_that_isnt_the_accounts_isnt_called(self) -> None:
        theirs = str(stored_slack_connection(str(ulid.ulid())).id)
        found, call = self._names([Recipient(theirs, CHANNEL, "C1"), Recipient(str(ulid.ulid()), CHANNEL, "C2")])
        self.assertEqual((found.named, call.call_count), ({}, 0))

    def test_past_the_budget_the_rest_are_left_out(self) -> None:
        # The operation's own clock, not the process's.
        clock = iter([0, 0, names_module.BUDGET_SECONDS])
        with mock.patch.object(names_module, "time", SimpleNamespace(monotonic=lambda: next(clock))):
            found, call = self._names([self._to(CHANNEL, "C1"), self._to(CHANNEL, "C2")], info("launches"))
        self.assertEqual((found.named, call.call_count), ({self._to(CHANNEL, "C1"): "launches"}, 1))

    def test_a_kind_with_no_call_to_name_it_raises(self) -> None:
        with self.assertRaises(ValueError):
            names_module._name_call(mock.Mock(), "team")  # ty: ignore[invalid-argument-type]
