"""Slack's settings as a save reads them, and the channel and user lists:
every page read, by name, entries that aren't a channel (or a user a step
can post to) left out, and an incomplete list said when it stops short."""

from unittest import mock

import httpx
from django.test import SimpleTestCase
from pydantic import ValidationError

from integrations.services import ConnectionNeeded
from integrations.slack.exceptions import SlackRefused, Unreachable
from integrations.slack.services import client as client_module
from integrations.slack.services.client import SCOPES_RELAYED_MAX, UNKNOWN_ERROR, SlackClient, read_answer
from openmagpie_schema.connections import CONNECTION_NAME_MAX, ConnectionKind
from openmagpie_schema.masking import REDACTED
from openmagpie_schema.slack import SLACK_API_URL, SlackSettings


def page(names: list[str], cursor: str = "") -> httpx.Response:
    channels = [{"id": f"C{name}", "name": name, "is_private": False, "is_member": True} for name in names]
    return httpx.Response(200, json={"ok": True, "channels": channels, "response_metadata": {"next_cursor": cursor}})


def page_refused(error: str) -> httpx.Response:
    return httpx.Response(200, json={"ok": False, "error": error})


class SlackSettingsTests(SimpleTestCase):
    def test_a_bot_token_is_needed_and_slacks_api_is_the_default_address(self) -> None:
        settings = SlackSettings(bot_token="  xoxb-test-token ")
        self.assertEqual((settings.api_url, settings.bot_token), (SLACK_API_URL, "xoxb-test-token"))
        # Masked, an edit sending it back keeps the saved one.
        self.assertEqual(SlackSettings(bot_token=REDACTED).bot_token, REDACTED)

    def test_a_token_that_isnt_a_bot_token_is_refused_saying_which_to_use(self) -> None:
        for token in ("xoxp-user-token", "xapp-app-token", "", "xoxb-has space", "xoxb-"):
            with self.subTest(token=token), self.assertRaises(ValidationError) as caught:
                SlackSettings(bot_token=token)
            self.assertEqual(caught.exception.errors()[0]["loc"], ("bot_token",))
        with self.assertRaises(ValidationError) as caught:
            SlackSettings(bot_token="xoxb-has\u200bzero-width")
        self.assertIn("the bot token has a character", str(caught.exception))

    def test_a_saved_token_that_cant_be_read_is_named_a_bot_token(self) -> None:
        refusal = ConnectionNeeded.key_unreadable(ConnectionKind.SLACK, "c1", SlackSettings)
        self.assertEqual(str(refusal), "The saved Slack bot token can't be used anymore.")

    def test_an_api_address_with_a_sign_in_or_a_query_is_refused_saying_which(self) -> None:
        for url, words in (
            ("https://user:pw@slack.com/api", "leave the username and password out"),
            ("https://slack.com/api?x=1", "without # or ?"),
            ("ftp://slack.com/api", "the API address"),
        ):
            with self.subTest(url=url), self.assertRaises(ValidationError) as caught:
                SlackSettings(api_url=url, bot_token="xoxb-test-token")
            self.assertIn(words, str(caught.exception))
        self.assertEqual(
            SlackSettings(api_url="https://slack-gov.com/api/", bot_token="xoxb-t").api_url, "https://slack-gov.com/api"
        )


class SlackChannelsTests(SimpleTestCase):
    def _channels(self, *answers: httpx.Response | Exception) -> tuple[tuple, mock.MagicMock]:
        with (
            mock.patch("integrations.slack.services.client.outbound_block_reason", return_value=None),
            mock.patch("integrations.slack.services.client.guarded_request", side_effect=list(answers)) as call,
        ):
            listed = SlackClient(api_url=SLACK_API_URL, bot_token="xoxb-test-token").channels()
        return (listed.items, listed.complete), call

    def test_every_page_is_read_and_the_list_is_by_name(self) -> None:
        (channels, complete), call = self._channels(page(["sales", "alerts"], cursor="next"), page(["leads"]))
        self.assertEqual([channel.name for channel in channels], ["alerts", "leads", "sales"])
        self.assertTrue(complete)
        self.assertEqual(call.call_count, 2)
        self.assertEqual(call.call_args.kwargs["params"]["cursor"], "next")
        self.assertEqual(call.call_args.kwargs["params"]["types"], "public_channel,private_channel")

    def test_an_entry_that_isnt_a_channel_is_left_out(self) -> None:
        body = {
            "ok": True,
            "channels": [{"id": "C1", "name": "ok"}, {"name": "no id"}, {"id": "", "name": "x"}, "text"],
        }
        (channels, _), _ = self._channels(httpx.Response(200, json=body))
        self.assertEqual([channel.id for channel in channels], ["C1"])

    def test_a_list_that_stops_at_the_most_kept_says_so(self) -> None:
        with mock.patch.object(client_module, "CHANNELS_MAX", 2):
            (channels, complete), call = self._channels(page(["a", "b"], cursor="more"))
        self.assertEqual((len(channels), complete, call.call_count), (2, False, 1))

    def test_a_later_page_that_fails_answers_what_was_read_as_incomplete(self) -> None:
        for failure in (httpx.ReadTimeout("slow"), httpx.Response(429), page_refused("service_unavailable")):
            with self.subTest(failure=failure):
                (channels, complete), _ = self._channels(page(["sales"], cursor="next"), failure)
                self.assertEqual(([channel.name for channel in channels], complete), (["sales"], False))

    def test_a_first_page_that_fails_is_raised(self) -> None:
        with self.assertRaises(Unreachable):
            self._channels(httpx.ReadTimeout("slow"))

    def test_the_list_stops_within_its_budget(self) -> None:
        # Each page's timeout is a third of what's left (a page can take three times it).
        clock = iter([0.0, 0.0, 7.0])
        with mock.patch.object(client_module.time, "monotonic", side_effect=lambda: next(clock)):
            (channels, complete), call = self._channels(page(["sales"], cursor="next"), page(["leads"]))
        self.assertEqual((len(channels), complete, call.call_count), (1, False, 1))
        self.assertLessEqual(3 * call.call_args.kwargs["timeout"], client_module.LIST_BUDGET_SECONDS)

    def test_slacks_refusal_is_raised_with_its_code(self) -> None:
        answer = httpx.Response(200, json={"ok": False, "error": "missing_scope", "needed": "channels:read"})
        with self.assertRaises(SlackRefused) as caught:
            self._channels(answer)
        self.assertEqual((caught.exception.missing_scope, caught.exception.needed), (True, ("channels:read",)))


class SlackUsersTests(SimpleTestCase):
    def _users(self, *answers: httpx.Response) -> tuple[tuple, mock.MagicMock]:
        with (
            mock.patch("integrations.slack.services.client.outbound_block_reason", return_value=None),
            mock.patch("integrations.slack.services.client.guarded_request", side_effect=list(answers)) as call,
        ):
            listed = SlackClient(api_url=SLACK_API_URL, bot_token="xoxb-test-token").users()
        return (listed.items, listed.complete), call

    def test_every_page_is_read_by_the_name_people_see_and_only_users_a_step_can_post_to(self) -> None:
        first = [
            {"id": "U2", "name": "zed", "profile": {"display_name": "", "real_name": "Bea"}},
            {"id": "U3", "name": "gone", "deleted": True},
            {"id": "B1", "name": "bot", "is_bot": True},
        ]
        # Ids the step refuses (too long, not Slack's shape, a DM's) are left out, not a failed list.
        second = [
            {"id": "U1", "name": "al"},
            {"id": "not an id!", "name": "odd"},
            {"id": "U" + "A" * 70, "name": "long"},
            {"id": "d1_x", "name": "lower"},
            {"id": "D0123ABCD", "name": "dm"},
            "not a user",
        ]
        (users, complete), call = self._users(
            httpx.Response(200, json={"ok": True, "members": first, "response_metadata": {"next_cursor": "next"}}),
            httpx.Response(200, json={"ok": True, "members": second}),
        )
        self.assertEqual([(found.id, found.name) for found in users], [("U1", "al"), ("U2", "Bea")])
        self.assertTrue(complete)
        self.assertEqual(call.call_args_list[0].args[1], f"{SLACK_API_URL}/users.list")
        self.assertEqual(call.call_args.kwargs["params"]["cursor"], "next")


class SlackAnswerTests(SimpleTestCase):
    """What's kept of what answers at the API address: Slack's shapes only."""

    def test_an_error_code_and_scopes_of_another_shape_arent_relayed(self) -> None:
        body = {"ok": False, "error": "missing_scope", "needed": "chat:write," + "x" * 5000 + ",<b>," + "a," * 50}
        with self.assertRaises(SlackRefused) as caught:
            read_answer(httpx.Response(200, json=body))
        self.assertEqual(caught.exception.needed[0], "chat:write")
        self.assertEqual(len(caught.exception.needed), SCOPES_RELAYED_MAX)
        with self.assertRaises(SlackRefused) as caught:
            read_answer(httpx.Response(200, json={"ok": False, "error": "xoxb-echoed token here"}))
        self.assertEqual(caught.exception.error, UNKNOWN_ERROR)

    def test_a_workspace_name_is_kept_printable_trimmed_and_bounded(self) -> None:
        answer = {"ok": True, "team": "  Ac\x00me " + "x" * 500, "team_id": "T1", "user": "bot"}
        with (
            mock.patch("integrations.slack.services.client.outbound_block_reason", return_value=None),
            mock.patch(
                "integrations.slack.services.client.guarded_request", return_value=httpx.Response(200, json=answer)
            ),
        ):
            workspace = SlackClient(api_url=SLACK_API_URL, bot_token="xoxb-test-token").auth_test()
        self.assertTrue(workspace.team.startswith("Acme"))
        self.assertEqual(len(workspace.team), CONNECTION_NAME_MAX)
        self.assertEqual(workspace.team_id, "T1")
