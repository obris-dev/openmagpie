"""A Slack step's run and its Send a test: a run posts the message to
`chat.postMessage` with the connection's bot token, its fields in the
step's order, and what each card showed reads back from what was sent;
Slack's refusal in its 200 answer (or its 429) is the run's state and
words, the call still logged, and a refused token makes its connection due
for a check; a connection that can't be posted through says why without a
call; Send a test marks its message as a test and says why Slack refused."""

import contextlib
import json
from datetime import timedelta
from typing import Any
from unittest import mock

import httpx
import ulid
from django.utils import timezone

from integrations.models import Connection
from integrations.slack.message import CARDS_MAX, TEST_NOTE
from integrations.testing import SLACK_TOKEN, stored_slack_connection
from openmagpie_schema.watch_enums import DeliveryCadence, WatchActionRunState
from watches import run_messages
from watches.actions.protocol import ActionContext, ActionItem, ActionResult, OutboundActionResult
from watches.actions.slack import SlackAction
from watches.models import WatchAction
from watches.slack_testing import POST_URL, SlackStepTestCase, to_user


def answered(status: int, **body: Any) -> httpx.Response:
    return httpx.Response(status, json=body, request=httpx.Request("POST", POST_URL))


class SlackStepRunTests(SlackStepTestCase):
    def _run(self, *answers: httpx.Response, **config: Any) -> tuple[ActionResult, list[dict]]:
        action = WatchAction(id=ulid.ulid(), account_id=self.account_id, kind="slack", config=self._config(**config))
        item = ActionItem(
            data={"title": "A gateway for local teams", "url": "https://news.example.com/1"},
            key="hn:1",
            source_label="Hacker News",
            source_kind="hn_feed",
            inputs={"Points": 214, "Company": "Acme"},
        )
        context = ActionContext(watch_id="w", watch_name="LLM launches", delivery=DeliveryCadence.INSTANT)
        sent: list[dict] = []
        queue = list(answers)

        def fake_request(method, url, **kwargs):
            sent.append(
                {"method": method, "url": url, "headers": kwargs["headers"], "body": json.loads(kwargs["content"])}
            )
            return queue.pop(0)

        with (
            mock.patch("watches.actions._http_delivery.outbound_block_reason", return_value=None),
            mock.patch("watches.actions._http_delivery.httpx.request", side_effect=fake_request),
        ):
            result = SlackAction().run(action, items=[item], context=context)
        return result, sent

    def test_a_run_posts_the_card_with_the_bot_token_and_what_it_showed_reads_back(self) -> None:
        # A larger digest drains in messages of at most this many cards (Slack's block limit).
        self.assertEqual(SlackAction.max_batch_items, CARDS_MAX)
        fields = [{"label": "Points", "input": "score"}, {"label": "Company", "input": "author"}]
        result, [sent] = self._run(answered(200, ok=True), fields=fields)
        self.assertEqual(result.state, WatchActionRunState.SUCCEEDED)
        self.assertEqual((sent["url"], sent["headers"]["Authorization"]), (POST_URL, f"Bearer {SLACK_TOKEN}"))
        self.assertEqual(sent["body"]["channel"], "C0123ABCD")
        self.assertEqual(
            sent["body"]["blocks"][0]["text"]["text"],
            "*<https://news.example.com/1|A gateway for local teams>*\n*Points:* 214\n*Company:* Acme",
        )
        self.assertEqual(
            SlackAction().delivered_item(sent["body"], key="hn:1"),
            {
                "title": "A gateway for local teams",
                "url": "https://news.example.com/1",
                "Points": "214",
                "Company": "Acme",
            },
        )
        self.assertIsNone(SlackAction().delivered_item(sent["body"], key="hn:2"))

    def test_a_step_to_a_user_posts_to_their_id(self) -> None:
        result, [sent] = self._run(answered(200, ok=True), recipient=to_user("U0123ABCD"))
        self.assertEqual((result.state, sent["body"]["channel"]), (WatchActionRunState.SUCCEEDED, "U0123ABCD"))
        for code in ("user_not_found", "user_disabled"):
            with self.subTest(code=code):
                result, _ = self._run(answered(200, ok=False, error=code), recipient=to_user("U0123ABCD"))
                self.assertEqual(result.error, run_messages.SLACK_RECIPIENT_GONE)

    def test_slacks_refusal_is_the_runs_state_and_words_and_the_call_is_logged(self) -> None:
        cases = (
            ("not_in_channel", WatchActionRunState.ERRORED, run_messages.SLACK_NOT_IN_CHANNEL),
            ("channel_not_found", WatchActionRunState.ERRORED, run_messages.SLACK_RECIPIENT_GONE),
            ("invalid_auth", WatchActionRunState.ERRORED, run_messages.SLACK_TOKEN_REFUSED),
            ("ratelimited", WatchActionRunState.FAILED, run_messages.SLACK_RATE_LIMITED),
            ("internal_error", WatchActionRunState.FAILED, run_messages.TRANSIENT),
        )
        for code, state, words in cases:
            with self.subTest(code=code):
                result, _ = self._run(answered(200, ok=False, error=code))
                self.assertEqual((result.state, result.error), (state, words))
                assert isinstance(result, OutboundActionResult)
                self.assertEqual((result.outbound.http_status, result.result["error"]), (200, code))
        # Slack's own way to ask to slow down is a 429.
        result, _ = self._run(answered(429, ok=False, error="ratelimited"))
        self.assertEqual((result.state, result.error), (WatchActionRunState.FAILED, run_messages.SLACK_RATE_LIMITED))

    def test_a_refused_token_makes_its_connection_due_for_a_check(self) -> None:
        later = timezone.now() + timedelta(days=1)
        Connection.objects.filter(id=self.connection_id).update(report_due_at=later)
        self._run(answered(200, ok=False, error="not_in_channel"))
        self.assertEqual(Connection.objects.get(id=self.connection_id).report_due_at, later)
        self._run(answered(200, ok=False, error="token_revoked"))
        self.assertLess(Connection.objects.get(id=self.connection_id).report_due_at, later)

    def test_a_connection_that_cant_be_posted_through_errors_the_run_without_a_call(self) -> None:
        theirs = stored_slack_connection(str(ulid.ulid()))
        for connection_id in (str(ulid.ulid()), str(theirs.id)):
            with self.subTest(connection_id=connection_id):
                result, sent = self._run(connection_id=connection_id)
                self.assertEqual(
                    (result.state, result.error, sent),
                    (WatchActionRunState.ERRORED, run_messages.SLACK_CONNECTION_GONE, []),
                )
        # An address this server's policy doesn't call (as the connection was saved, or the policy now).
        with mock.patch("integrations.services._connection._reads.outbound_block_reason", return_value="private"):
            result, sent = self._run()
        self.assertEqual((result.error, sent), (run_messages.SLACK_ADDRESS_BLOCKED, []))

    def _test(self, said: httpx.Response) -> tuple[dict[str, Any], list[dict]]:
        watch = self._watch().json()
        sent: list[dict] = []

        def fake_stream(method, url, **kwargs):
            sent.append(json.loads(kwargs["content"]))
            return contextlib.nullcontext(said)

        with (
            mock.patch("watches.actions._http_delivery.outbound_block_reason", return_value=None),
            mock.patch("watches.actions._http_delivery.httpx.stream", side_effect=fake_stream),
        ):
            answer = self.client.post(f"/v1/watches/{watch['id']}/actions/test", self._step(), format="json")
        self.assertEqual(answer.status_code, 200, answer.content)
        return answer.json(), sent

    def test_send_a_test_marks_its_message_and_says_why_slack_refused(self) -> None:
        body, [sent] = self._test(answered(200, ok=False, error="not_in_channel"))
        self.assertEqual(
            (body["ok"], body["http_status"], body["error"], body["detail"]),
            (False, 200, run_messages.SLACK_NOT_IN_CHANNEL, "not_in_channel"),
        )
        self.assertEqual(sent["blocks"][0]["elements"][0]["text"], TEST_NOTE)
        self.assertTrue(sent["text"].startswith("Test: "))
        # Asked to slow down, it says so; Slack's own trouble shows by its status.
        for status, code, words in ((200, "ratelimited", run_messages.SLACK_RATE_LIMITED), (503, "x", None)):
            with self.subTest(code=code):
                body, _ = self._test(answered(status, ok=False, error=code))
                self.assertEqual((body["ok"], body["http_status"], body["error"]), (False, status, words))
