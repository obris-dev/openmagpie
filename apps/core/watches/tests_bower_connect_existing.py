"""`POST /v1/watches/<id>/connect-bower` with `webhook_url`: an existing
signal's columns read from its URL and matched to the item fields."""

import io
import logging
from typing import Any
from unittest import mock

import httpx

from common.safe_http import SsrfBlocked
from integrations.models import OpenBowerSignal
from watches.models import WatchAction
from watches.tests_bower_connect import KEY, LOGGED_BY, _WatchWithSources

SIGNAL_URL = "https://api.example.io/v1/signals/01EXISTING/ingest/tok_existing"


def _schema(*columns: tuple[str, str, str]) -> httpx.Response:
    body = {"columns": [{"key": key, "label": label, "type": kind} for key, label, kind in columns]}
    return httpx.Response(200, json=body, request=httpx.Request("GET", "x"))


class BowerConnectExistingTests(_WatchWithSources):
    """`webhook_url`: an existing signal, its columns read from the URL."""

    def _attach(
        self, answer: httpx.Response, *, dry_run: bool = False, url: str = SIGNAL_URL, **extra: Any
    ) -> tuple[Any, Any]:
        stream = io.StringIO()
        handler = logging.StreamHandler(stream)
        loggers = [logging.getLogger(name) for name in LOGGED_BY]
        for logger in loggers:
            logger.addHandler(handler)
        query = "?dry_run=true" if dry_run else ""
        try:
            with (
                mock.patch("integrations.openbower.services.client._get", return_value=answer) as get,
                mock.patch("integrations.openbower.services.client._post") as post,
            ):
                resp = self.client.post(
                    f"/v1/watches/{self.watch_id}/connect-bower{query}", {"webhook_url": url, **extra}, format="json"
                )
        finally:
            for logger in loggers:
                logger.removeHandler(handler)
        post.assert_not_called()
        self.assertNotIn("tok_existing", stream.getvalue())
        self.assertNotIn("tok_existing", resp.content.decode())
        return resp, get

    def test_an_existing_signal_is_matched_by_label_and_type(self) -> None:
        answer = _schema(
            ("c_title", "title", "text"),
            ("c_when", "Occurred at", "date"),
            ("c_notes", "Notes", "text"),
            ("c_sub", "Subreddit", "number"),
        )
        resp, get = self._attach(answer)
        self.assertEqual(resp.status_code, 201, resp.content)
        get.assert_called_once()
        self.assertEqual(get.call_args.args[0], SIGNAL_URL)
        body = resp.json()
        self.assertEqual(body["external_id"], "01EXISTING")
        fields = {c["key"]: c["field"] for c in body["columns"]}
        # FAILS if labels match case-sensitively, a date column refuses a
        # timestamp, or a number column takes text.
        self.assertEqual(fields, {"c_title": "title", "c_when": "occurred_at", "c_notes": "", "c_sub": ""})
        self.assertIn("subreddit", body["unmatched_fields"])
        self.assertNotIn("title", body["unmatched_fields"])
        # Saved in Settings under the watch's name (its URL read once), and the step points at it.
        saved = OpenBowerSignal.objects.get(account_id=self.account_id)
        self.assertEqual((saved.name, saved.external_id, body["signal_id"]), ("Mentions", "01EXISTING", str(saved.id)))
        action = WatchAction.objects.get(id=body["action"]["id"])
        self.assertEqual((action.config["signal_id"], action.config["url"]), (str(saved.id), None))
        self.assertEqual(action.config["columns"], {"c_title": "title", "c_when": "occurred_at"})

    def test_a_signal_already_saved_is_pointed_at_not_saved_again(self) -> None:
        first, _get = self._attach(_schema(("c_title", "Title", "text")), name="Leads")
        self.assertEqual(first.status_code, 201, first.content)
        again, _get = self._attach(_schema(("c_title", "Title", "text")), name="Other name")
        self.assertEqual(again.status_code, 201, again.content)
        # FAILS (a refusal: "already saved") if the second connect imports it again.
        saved = OpenBowerSignal.objects.get(account_id=self.account_id)
        self.assertEqual((again.json()["signal_id"], again.json()["signal_name"]), (str(saved.id), "Leads"))
        self.assertEqual(WatchAction.objects.filter(kind="bower", config__signal_id=str(saved.id)).count(), 2)

    def test_a_dry_run_reads_the_columns_and_adds_nothing(self) -> None:
        resp, get = self._attach(_schema(("c_title", "Title", "text")), dry_run=True)
        self.assertEqual(resp.status_code, 200, resp.content)
        get.assert_called_once()
        self.assertTrue(resp.json()["dry_run"])
        self.assertIsNone(resp.json()["action"])
        self.assertFalse(WatchAction.objects.filter(kind="bower").exists())

    def test_fields_match_only_the_chosen_fields(self) -> None:
        answer = _schema(("c_title", "Title", "text"), ("c_sub", "Subreddit", "text"))
        resp, _get = self._attach(answer, fields=["title"])
        self.assertEqual(resp.status_code, 201, resp.content)
        body = resp.json()
        # FAILS if a column whose field was left out is still filled.
        self.assertEqual({c["key"]: c["field"] for c in body["columns"]}, {"c_title": "title", "c_sub": ""})
        self.assertEqual(body["unmatched_fields"], [])
        self.assertIn("subreddit", body["left_out_fields"])
        action = WatchAction.objects.get(id=body["action"]["id"])
        self.assertEqual(action.config["columns"], {"c_title": "title"})

    def test_a_chosen_field_no_column_takes_is_refused(self) -> None:
        resp, _get = self._attach(_schema(("c_title", "Title", "text")), dry_run=True, fields=["title", "subreddit"])
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertIn("no column of the signal takes subreddit", resp.content.decode())

    def test_a_signal_no_field_matches_is_refused(self) -> None:
        resp, _get = self._attach(_schema(("c_x", "Deal size", "number")))
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertFalse(WatchAction.objects.filter(kind="bower").exists())

    def test_a_refused_url_says_to_copy_the_current_one(self) -> None:
        refusal = httpx.Response(404, json={"detail": "Not found."}, request=httpx.Request("GET", "x"))
        resp, _get = self._attach(refusal)
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertIn("current URL", resp.content.decode())
        self.assertFalse(WatchAction.objects.filter(kind="bower").exists())

    def test_openbower_unable_to_answer_now_is_a_502_not_a_rotated_url(self) -> None:
        outage = httpx.Response(503, json={"detail": "down"}, request=httpx.Request("GET", "x"))
        resp, _get = self._attach(outage)
        # FAILS if an outage tells the user to copy a new URL.
        self.assertEqual(resp.status_code, 502, resp.content)
        self.assertNotIn("current URL", resp.content.decode())

    def test_another_refusal_does_not_blame_the_url(self) -> None:
        refusal = httpx.Response(400, json={"detail": "bad"}, request=httpx.Request("GET", "x"))
        resp, _get = self._attach(refusal)
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertNotIn("current URL", resp.content.decode())

    def test_a_malformed_webhook_url_is_said_under_its_own_name(self) -> None:
        resp = self.client.post(f"/v1/watches/{self.watch_id}/connect-bower", {"webhook_url": "nope"}, format="json")
        # FAILS (`existing.webhook_url`, the route pydantic took) if the route is left in the path.
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertEqual(list(resp.json()), ["webhook_url"])

    def test_a_blocked_webhook_url_is_refused_before_any_call(self) -> None:
        with (
            mock.patch(
                "integrations.openbower.services.client.outbound_block_reason", return_value="a private address"
            ),
            mock.patch("integrations.openbower.services.client.guarded_request") as get,
        ):
            resp = self.client.post(
                f"/v1/watches/{self.watch_id}/connect-bower", {"webhook_url": SIGNAL_URL}, format="json"
            )
        # FAILS if the SSRF check is skipped before the schema read.
        self.assertEqual(resp.status_code, 400, resp.content)
        # Under the body's own field, as a form shows it.
        self.assertEqual(resp.json(), {"webhook_url": ["This server can't send to that address: a private address."]})
        self.assertNotIn("tok_existing", resp.content.decode())
        get.assert_not_called()

    def test_a_webhook_url_resolving_somewhere_blocked_at_the_read_is_the_requests_400(self) -> None:
        with (
            mock.patch("integrations.openbower.services.client.outbound_block_reason", return_value=None),
            mock.patch("integrations.openbower.services.client.guarded_request", side_effect=SsrfBlocked("10.0.0.1")),
        ):
            resp = self.client.post(
                f"/v1/watches/{self.watch_id}/connect-bower", {"webhook_url": SIGNAL_URL}, format="json"
            )
        # FAILS (a 409 reconnect or a 500) if the pinned refusal isn't the request's own 400.
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertEqual(
            resp.json()["webhook_url"], ["This server can't send to that address: it resolves to a blocked address."]
        )
        self.assertNotIn("tok_existing", resp.content.decode())

    def test_a_url_that_is_not_a_signal_webhook_is_refused_before_any_call(self) -> None:
        resp, get = self._attach(_schema(("c_title", "Title", "text")), url="https://api.example.io/v1/other/thing")
        self.assertEqual(resp.status_code, 400, resp.content)
        get.assert_not_called()

    def test_a_body_naming_no_route_says_which_to_give(self) -> None:
        resp = self.client.post(f"/v1/watches/{self.watch_id}/connect-bower", {"rank": 0}, format="json")
        self.assertEqual(resp.status_code, 400, resp.content)
        # FAILS if a body with neither URL falls to one route's missing-field error.
        self.assertIn("give webhook_url to connect an existing signal", resp.content.decode())

    def test_both_connects_at_once_is_a_400(self) -> None:
        resp = self.client.post(
            f"/v1/watches/{self.watch_id}/connect-bower",
            {"webhook_url": SIGNAL_URL, "new_signal": True},
            format="json",
        )
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertIn("leave out new_signal and columns", resp.content.decode())
        self.assertNotIn(KEY, resp.content.decode())

    def test_a_blank_name_is_the_default_and_a_bad_one_or_long_url_is_refused_before_reading(self) -> None:
        blank, _get = self._attach(_schema(("c_title", "Title", "text")), name="   ")
        # FAILS (a 500 after OpenBower was read) if a blank name reaches the import.
        self.assertEqual((blank.status_code, blank.json()["signal_name"]), (201, "Mentions"))
        cases: dict[str, dict[str, Any]] = {
            "a NUL in the name": {"name": "a\x00b"},
            "a URL past its limit": {"url": SIGNAL_URL + "x" * 2100},
        }
        for case, extra in cases.items():
            with self.subTest(case):
                resp, get = self._attach(_schema(("c_title", "Title", "text")), **extra)
                self.assertEqual(resp.status_code, 400, resp.content)
                get.assert_not_called()

    def test_a_second_signal_from_the_same_watch_takes_the_next_free_name(self) -> None:
        first, _get = self._attach(_schema(("c_title", "Title", "text")))
        other = SIGNAL_URL.replace("01EXISTING", "01OTHER")
        second, _get = self._attach(_schema(("c_title", "Title", "text")), url=other)
        # FAILS ("Another signal is named Mentions") if a default name isn't numbered.
        self.assertEqual((first.json()["signal_name"], second.json()["signal_name"]), ("Mentions", "Mentions 2"))

    def test_a_name_given_and_taken_is_refused_in_the_dry_run_too(self) -> None:
        self._attach(_schema(("c_title", "Title", "text")), name="Leads")
        other = SIGNAL_URL.replace("01EXISTING", "01OTHER")
        for dry_run in (True, False):
            with self.subTest(dry_run=dry_run):
                resp, get = self._attach(
                    _schema(("c_title", "Title", "text")), url=other, name="Leads", dry_run=dry_run
                )
                # FAILS (a dry run that passes what the connect refuses) if the preview skips the name.
                self.assertEqual(resp.status_code, 400, resp.content)
                self.assertIn("Another signal is named Leads.", resp.content.decode())
                get.assert_not_called()

    def test_a_saved_signal_given_a_rotated_url_is_refused_not_left_on_the_old_one(self) -> None:
        self._attach(_schema(("c_title", "Title", "text")), name="Leads")
        rotated = SIGNAL_URL.replace("tok_existing", "tok_rotated")
        resp, get = self._attach(_schema(("c_title", "Title", "text")), url=rotated)
        # FAILS (a step pointing at a URL OpenBower no longer takes) if the saved one is reused as is.
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertIn("saved as Leads with another webhook URL", resp.content.decode())
        get.assert_not_called()
        self.assertEqual(WatchAction.objects.filter(kind="bower").count(), 1)

    def test_step_id_points_the_watchs_own_step_at_an_existing_signal(self) -> None:
        own = {
            "url": "https://bower.example.com/v1/signals/01A/ingest/tok",
            "columns": {"c_title": "title"},
            "delivery": "digest",
            "digest_interval_seconds": 3600,
        }
        added = self.client.post(
            f"/v1/watches/{self.watch_id}/actions", {"kind": "bower", "config": own}, format="json"
        )
        step_id = added.json()["action"]["id"]
        resp, _get = self._attach(_schema(("c_title", "Title", "text")), step_id=step_id)
        self.assertEqual(resp.status_code, 201, resp.content)
        # The same step, now sending to the imported signal, its timing kept.
        config = WatchAction.objects.get(id=step_id).config
        saved = OpenBowerSignal.objects.get(account_id=self.account_id)
        self.assertEqual(WatchAction.objects.filter(kind="bower").count(), 1)
        self.assertEqual((config["signal_id"], config["url"], config["delivery"]), (str(saved.id), None, "digest"))
        self.assertEqual(config["columns"], {"c_title": "title"})
