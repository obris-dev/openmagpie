"""`POST /v1/watches/<id>/connect-bower`: the OpenBower create it makes, the
bower action it adds, and that the key is kept nowhere."""

import io
import json
import logging
from collections.abc import Callable
from typing import Any
from unittest import mock

import httpx
import ulid
from django.db import DatabaseError
from django.test import TestCase
from rest_framework.test import APIClient

from accounts.services import AccountService
from auth_api.operations.signup import SignupOperation
from feeds.models import Feed, Source
from integrations.models import Connection, OpenBowerSignal
from integrations.testing import stored_connection
from watches.models import WatchAction, WatchFeed

API_URL = "https://api.example.io"
KEY = "ob_live_secretkey"
NEW = {"new_signal": True}
# The loggers a connect writes through: its own, and its calls to OpenBower's.
LOGGED_BY = ("watches", "integrations.openbower")
WEBHOOK_URL = "https://api.example.io/v1/signals/01SIG/ingest/tok_secret"
# Every field a reddit source's items have that a cell can hold, in order.
REDDIT_FIELDS = ["title", "content", "url", "external_url", "author", "occurred_at", "permalink", "subreddit"]

type Answer = httpx.Response | Exception | Callable[[dict], httpx.Response]


def _answer(body: dict) -> httpx.Response:
    return httpx.Response(201, json=body, request=httpx.Request("POST", "x"))


def _made(sent: dict) -> httpx.Response:
    """OpenBower's create answer for what was sent."""
    return _answer(_created(sent["json"]["columns"]))


def _created(columns: list[dict]) -> dict:
    """OpenBower's create answer: keys derived from the labels sent, unlike
    Magpie's field names, so a map keyed on the wrong side shows."""
    made = [
        {"key": "f_" + c["label"].lower().replace(" ", "_"), "label": c["label"], "type": c["type"], "kind": "data"}
        for c in columns
    ]
    return {
        "sheet": {"id": "01SIG", "label": "Mentions", "columns": made},
        "type": "custom",
        "webhook_url": WEBHOOK_URL,
    }


class _WatchWithSources(TestCase):
    """A signed-in account's watch over one reddit source."""

    def setUp(self) -> None:
        self.user = SignupOperation(email="bower@example.com", password="Str0ng-Passw0rd!").run()
        self.account_id = AccountService.Global.primary_account_id_for(user_id=str(self.user.id))
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        feed = Feed.objects.create(
            account_id=self.account_id, user_id=str(self.user.id), name="f", kind="curated", data={}
        )
        Source.objects.create(
            id=str(ulid.ulid()),
            account_id=self.account_id,
            feed_id=str(feed.id),
            kind="reddit_subreddit",
            spec={"kind": "reddit_subreddit", "subreddit": "saas"},
            spec_hash="h1",
        )
        resp = self.client.post("/v1/watches", {"name": "Mentions", "feed_ids": [str(feed.id)]}, format="json")
        self.assertEqual(resp.status_code, 201, resp.content)
        self.watch_id = resp.json()["id"]
        # The account's OpenBower connection, which a new signal is created with.
        self.openbower = stored_connection(
            account_id=str(self.account_id),
            user_id=str(self.user.id),
            settings={"server_url": API_URL},
            secrets={"api_key": KEY},
        )


class BowerConnectTests(_WatchWithSources):
    def _connect(self, answer: Answer, **extra: Any) -> tuple[Any, dict]:
        """POST a connect with OpenBower's side faked by `answer`: a response,
        an exception to raise, or a function of what was sent. Returns the
        endpoint's response and what was sent, with the logs written."""
        sent: dict = {}

        def fake_post(url, **kwargs):
            sent.update(url=url, **kwargs)
            if isinstance(answer, Exception):
                raise answer
            if isinstance(answer, httpx.Response):
                return answer
            return answer(sent)

        stream = io.StringIO()
        handler = logging.StreamHandler(stream)
        # Both apps a connect logs through (its calls to OpenBower are openbower's).
        loggers = [logging.getLogger(name) for name in LOGGED_BY]
        for logger in loggers:
            logger.addHandler(handler)
        try:
            with mock.patch("integrations.openbower.services.client._post", side_effect=fake_post):
                resp = self.client.post(f"/v1/watches/{self.watch_id}/connect-bower", {**NEW, **extra}, format="json")
        finally:
            for logger in loggers:
                logger.removeHandler(handler)
        sent["logs"] = stream.getvalue()
        return resp, sent

    def test_connect_creates_the_signal_from_the_item_fields_and_adds_the_action(self) -> None:
        # A trailing slash on the saved address isn't doubled.
        Connection.objects.filter(id=self.openbower.id).update(settings={"server_url": API_URL + "/"})
        resp, sent = self._connect(_made, fields=REDDIT_FIELDS)
        self.assertEqual(resp.status_code, 201, resp.content)

        self.assertEqual(sent["url"], "https://api.example.io/v1/signals")
        self.assertEqual(sent["headers"], {"Authorization": f"Bearer {KEY}"})
        self.assertEqual(sent["json"]["type"], "custom")
        self.assertEqual(sent["json"]["label"], "Mentions")
        columns = {c["label"]: c["type"] for c in sent["json"]["columns"]}
        # The shared fields lead; reddit's own follow; plumbing never rides.
        self.assertEqual(
            [c["label"] for c in sent["json"]["columns"]][:6],
            ["Title", "Content", "Url", "External url", "Author", "Occurred at"],
        )
        self.assertEqual(columns["Url"], "url")
        # A path, not a link: typed url it would show as a link that goes nowhere.
        self.assertEqual(columns["Permalink"], "text")
        self.assertEqual(columns["Occurred at"], "datetime")
        self.assertEqual(columns["Subreddit"], "text")
        for plumbing in ("Kind", "External id", "Source", "Parent external id"):
            self.assertNotIn(plumbing, columns)

        # The signal is saved in Settings, and the step points at it (never its URL).
        saved = OpenBowerSignal.objects.get(account_id=self.account_id)
        self.assertEqual((saved.name, saved.external_id), ("Mentions", "01SIG"))
        action = WatchAction.objects.get(id=resp.json()["action"]["id"])
        self.assertEqual(action.kind, "bower")
        self.assertEqual(action.config["signal_id"], str(saved.id))
        self.assertIsNone(action.config["url"])
        self.assertEqual(action.config["columns"]["f_subreddit"], "subreddit")
        self.assertEqual(action.config["columns"]["f_occurred_at"], "occurred_at")

        body = resp.json()
        self.assertFalse(body["dry_run"])
        self.assertEqual(
            (body["external_id"], body["signal_id"], body["signal_name"]), ("01SIG", str(saved.id), "Mentions")
        )
        self.assertIn(
            {"key": "f_subreddit", "label": "Subreddit", "type": "text", "field": "subreddit", "source": "subreddit"},
            body["columns"],
        )
        # FAILS if the key is stored or answered, or the answer shows the token.
        self.assertNotIn(KEY, json.dumps(action.config))
        self.assertNotIn(KEY, resp.content.decode())
        self.assertNotIn("tok_secret", resp.content.decode())
        self.assertNotIn(KEY, sent["logs"])

    def test_rank_places_the_action_ahead_of_an_existing_delivery(self) -> None:
        resp = self.client.post(
            f"/v1/watches/{self.watch_id}/actions", {"kind": "log", "config": {"prefix": "[x]"}}, format="json"
        )
        self.assertEqual(resp.status_code, 201, resp.content)

        resp, _sent = self._connect(_made, rank=0)
        self.assertEqual(resp.status_code, 201, resp.content)
        # FAILS if rank is dropped and the action appends after the log.
        chain = list(
            WatchAction.objects.filter(kind__in=["log", "bower"]).order_by("rank").values_list("kind", flat=True)
        )
        self.assertEqual(chain, ["bower", "log"])

    def test_an_openbower_refusal_is_relayed_and_nothing_is_added(self) -> None:
        refusal = httpx.Response(422, json={"detail": "Label taken."}, request=httpx.Request("POST", "x"))
        resp, sent = self._connect(refusal)
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertIn("Label taken.", resp.json()["detail"])
        self.assertNotIn(KEY, resp.content.decode())
        self.assertNotIn(KEY, sent["logs"])
        self.assertFalse(WatchAction.objects.filter(kind="bower").exists())

    def test_openbower_unable_to_answer_now_is_a_502(self) -> None:
        for status in (503, 429):
            with self.subTest(status=status):
                answer = httpx.Response(status, json={"detail": "busy"}, request=httpx.Request("POST", "x"))
                resp, _sent = self._connect(answer)
                # FAILS if OpenBower's own outage is reported as the request's fault.
                self.assertEqual(resp.status_code, 502, resp.content)
                self.assertIn("check OpenBower before trying again", resp.json()["detail"])
        self.assertFalse(WatchAction.objects.filter(kind="bower").exists())

    def test_openbower_down_is_a_502(self) -> None:
        resp, sent = self._connect(httpx.ConnectError("refused"))
        self.assertEqual(resp.status_code, 502, resp.content)
        # connect-bower's own next step (connecting it saves it and points the step), never Settings' "import it".
        self.assertIn("If it's there, connect it with its webhook URL", resp.json()["detail"])
        self.assertNotIn("import", resp.json()["detail"])
        # The capture hears the failure's log line (FAILS if it listens to the wrong logger), and no key in it.
        self.assertIn("create failed ConnectError", sent["logs"])
        self.assertNotIn(KEY, sent["logs"])
        self.assertFalse(WatchAction.objects.filter(kind="bower").exists())

    def test_a_watch_whose_feeds_have_no_sources_is_refused_before_any_call(self) -> None:
        resp = self.client.post("/v1/watches", {"name": "Empty", "feed_ids": []}, format="json")
        empty_id = resp.json()["id"]
        with mock.patch("integrations.openbower.services.client._post") as post:
            resp = self.client.post(f"/v1/watches/{empty_id}/connect-bower", NEW, format="json")
        self.assertEqual(resp.status_code, 400, resp.content)
        post.assert_not_called()

    def test_a_deleted_feed_still_subscribed_is_skipped(self) -> None:
        # A subscription the feed's delete left behind (it never removes them).
        WatchFeed.objects.create(account_id=self.account_id, watch_id=self.watch_id, feed_id=str(ulid.ulid()))
        # FAILS (a 500) if a subscription to a deleted feed is looked up as a feed.
        resp = self.client.post(
            f"/v1/watches/{self.watch_id}/connect-bower?dry_run=true",
            NEW,
            format="json",
        )
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertIn("subreddit", resp.json()["left_out_fields"])

    def test_a_dry_run_names_the_columns_and_calls_openbower_not_at_all(self) -> None:
        # FAILS if the preview reaches OpenBower or adds the action.
        with mock.patch("integrations.openbower.services.client._post") as post:
            resp = self.client.post(
                f"/v1/watches/{self.watch_id}/connect-bower?dry_run=true",
                {**NEW, "name": "Forum mentions"},
                format="json",
            )
        self.assertEqual(resp.status_code, 200, resp.content)
        post.assert_not_called()
        body = resp.json()
        self.assertTrue(body["dry_run"])
        self.assertIsNone(body["external_id"])
        self.assertIsNone(body["action"])
        self.assertEqual(body["signal_name"], "Forum mentions")
        self.assertIsNone(body["signal_id"])
        # Named no columns: it starts with the post's title and url, the rest left out to add.
        self.assertEqual([c["label"] for c in body["columns"]], ["Title", "Url"])
        self.assertIn("subreddit", body["left_out_fields"])
        for plumbing in ("kind", "external_id", "source", "parent_external_id"):
            self.assertNotIn(plumbing, body["left_out_fields"])
        self.assertFalse(WatchAction.objects.filter(kind="bower").exists())

    def test_fields_choose_the_columns_and_their_order(self) -> None:
        resp, sent = self._connect(_made, fields=["url", "title"])
        self.assertEqual(resp.status_code, 201, resp.content)
        # FAILS if fields is ignored or the columns keep the derived order.
        self.assertEqual([c["label"] for c in sent["json"]["columns"]], ["Url", "Title"])
        action = WatchAction.objects.get(id=resp.json()["action"]["id"])
        self.assertEqual(action.config["columns"], {"f_url": "url", "f_title": "title"})
        left_out = resp.json()["left_out_fields"]
        self.assertIn("subreddit", left_out)
        self.assertNotIn("title", left_out)

    def test_a_field_the_watch_does_not_produce_is_refused_before_any_call(self) -> None:
        with mock.patch("integrations.openbower.services.client._post") as post:
            resp = self.client.post(
                f"/v1/watches/{self.watch_id}/connect-bower?dry_run=true",
                {**NEW, "fields": ["title", "likes"]},
                format="json",
            )
        self.assertEqual(resp.status_code, 400, resp.content)
        post.assert_not_called()
        # Under the field it's about, as a form shows it.
        self.assertEqual(list(resp.json()), ["fields[1]"])
        detail = resp.content.decode()
        self.assertIn("no field likes", detail)
        self.assertIn("subreddit", detail)

    def test_a_repeated_field_is_a_400(self) -> None:
        resp = self.client.post(
            f"/v1/watches/{self.watch_id}/connect-bower",
            {**NEW, "fields": ["title", "title"]},
            format="json",
        )
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertIn("repeats title", resp.content.decode())

    def test_a_dry_run_lists_what_fields_left_out(self) -> None:
        resp = self.client.post(
            f"/v1/watches/{self.watch_id}/connect-bower?dry_run=true",
            {**NEW, "fields": ["title"]},
            format="json",
        )
        self.assertEqual(resp.status_code, 200, resp.content)
        body = resp.json()
        self.assertEqual([c["field"] for c in body["columns"]], ["title"])
        self.assertIn("content", body["left_out_fields"])

    def test_a_bad_cadence_is_refused_before_openbower_is_called(self) -> None:
        # FAILS if the cadence is checked only when the action is added,
        # after the signal already exists in OpenBower.
        for cadence in (
            {"delivery": "digest", "digest_interval_seconds": 0},
            {"delivery": "digest", "digest_interval_seconds": 5},
        ):
            for query in ("", "?dry_run=true"):
                with (
                    self.subTest(cadence=cadence, query=query),
                    mock.patch("integrations.openbower.services.client._post") as post,
                ):
                    resp = self.client.post(
                        f"/v1/watches/{self.watch_id}/connect-bower{query}",
                        {**NEW, **cadence},
                        format="json",
                    )
                    self.assertEqual(resp.status_code, 400, resp.content)
                    post.assert_not_called()
        self.assertFalse(WatchAction.objects.filter(kind="bower").exists())

    def test_a_signal_made_but_not_saved_says_to_connect_it_not_import_it(self) -> None:
        with mock.patch("vault.services.SecretOwnerWrites.create", side_effect=DatabaseError("down")):
            resp, _sent = self._connect(_made)
        # FAILS (Settings' "import it") if the save's refusal doesn't take the connect's next step.
        self.assertIn("couldn't be saved here. Connect it with its webhook URL", resp.json()["detail"])

    def test_a_create_answer_with_another_signal_s_url_is_never_connected(self) -> None:
        other = WEBHOOK_URL.replace("01SIG", "01OTHER")
        resp, _sent = self._connect(lambda sent: _answer({**_created(sent["json"]["columns"]), "webhook_url": other}))
        # FAILS (a step sending to another signal) if only Settings checks the answer.
        self.assertEqual(resp.status_code, 502, resp.content)
        self.assertIn("its webhook URL isn't that signal's", resp.json()["detail"])
        self.assertFalse(WatchAction.objects.filter(kind="bower").exists())

    def test_a_create_answer_missing_a_column_saves_the_signal_and_not_the_step(self) -> None:
        resp, sent = self._connect(lambda sent: _answer(_created(sent["json"]["columns"][1:])))
        self.assertEqual(resp.status_code, 409, resp.content)
        missing = sent["json"]["columns"][0]["label"]
        self.assertEqual(
            resp.json()["detail"],
            f"The signal Mentions was saved, but the step wasn't (OpenBower made it without {missing}). "
            "Point a step at Mentions rather than making another signal.",
        )
        self.assertTrue(OpenBowerSignal.objects.filter(account_id=self.account_id).exists())
        self.assertFalse(WatchAction.objects.filter(kind="bower").exists())
