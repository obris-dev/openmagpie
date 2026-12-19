"""`/v1/openbower/signals/import`: a signal saved by its webhook URL (no
connection needed), its columns read from OpenBower, its URL sealed in the vault and
never shown or logged; reads list and show it masked. Edits, refresh and
delete are `tests_signal_edits.py`; a create in OpenBower is
`tests_signal_create.py`."""

import io
import logging
from contextlib import contextmanager
from typing import Any
from unittest import mock

import httpx
from django.test import SimpleTestCase, TestCase
from rest_framework.test import APIClient

from accounts.services import AccountService
from auth_api.operations.signup import SignupOperation
from integrations.models import OpenBowerSignal
from integrations.openbower.services.client import SIGNAL_COLUMNS_MAX
from integrations.openbower.services.signals import OpenBowerSignalService
from integrations.openbower.views import SignalDetailView
from openmagpie_schema.openbower import OpenBowerSignalEdit, OpenBowerSignalImport
from vault.models import Secret
from vault.owners import SecretOwnerKind

TOKEN = "tok_secret_ingest"
SIGNAL_URL = f"https://api.openbower.example.com/v1/signals/01SIGNAL/ingest/{TOKEN}"
SHOWN = "https://api.openbower.example.com/***"
COLUMNS = [("c_company", "Company", "text"), ("c_link", "Link", "url")]


def columns_answer(*columns: tuple[str, str, str]) -> httpx.Response:
    """OpenBower's answer to a GET on a webhook URL: the signal's columns."""
    body = {"columns": [{"key": key, "label": label, "type": kind} for key, label, kind in columns or COLUMNS]}
    return httpx.Response(200, json=body, request=httpx.Request("GET", "x"))


class SignalApiCase(TestCase):
    """A signed-in account, and OpenBower faked at its one GET; nothing
    sent or answered may carry the token."""

    email = "signals@example.com"

    def setUp(self) -> None:
        user = SignupOperation(email=self.email, password="Str0ng-Passw0rd!").run()
        self.user_id = str(user.id)
        self.account_id = str(AccountService.Global.primary_account_id_for(user_id=self.user_id))
        self.client = APIClient()
        self.client.force_authenticate(user=user)

    @contextmanager
    def openbower(self, answer: httpx.Response | Exception | None = None):
        """OpenBower's answer to the column read (`get` is the fake), its
        log captured; nothing logged may carry the token."""
        stream = io.StringIO()
        handler = logging.StreamHandler(stream)
        logger = logging.getLogger("integrations.openbower")
        logger.addHandler(handler)
        get = mock.MagicMock(name="_get")
        if isinstance(answer, Exception):
            get.side_effect = answer
        else:
            get.return_value = answer or columns_answer()
        try:
            with mock.patch("integrations.openbower.services.client._get", get):
                yield get
        finally:
            logger.removeHandler(handler)
        self.assertNotIn(TOKEN, stream.getvalue())

    def post(self, body: dict[str, Any], *, dry_run: bool = False, answer: Any = None):
        query = "?dry_run=true" if dry_run else ""
        with self.openbower(answer) as get:
            resp = self.client.post(f"/v1/openbower/signals/import{query}", body, format="json")
        self.assertNotIn(TOKEN, resp.content.decode())
        return resp, get

    def imported(self, name: str = "Hiring leads", url: str = SIGNAL_URL) -> dict[str, Any]:
        resp, _get = self.post({"name": name, "webhook_url": url})
        self.assertEqual(resp.status_code, 201, resp.content)
        return resp.json()


class SignalImportTests(SignalApiCase):
    def test_an_import_saves_the_signal_its_columns_and_its_url_sealed(self) -> None:
        resp, get = self.post({"name": "Hiring leads", "webhook_url": SIGNAL_URL})
        self.assertEqual(resp.status_code, 201, resp.content)
        body = resp.json()
        self.assertEqual(body["external_id"], "01SIGNAL")
        self.assertEqual(body["webhook_url"], SHOWN)
        self.assertEqual([c["label"] for c in body["columns"]], ["Company", "Link"])
        self.assertEqual(get.call_args.args[0], SIGNAL_URL)
        row = OpenBowerSignal.objects.get(id=body["id"])
        self.assertNotIn(TOKEN, str(row.__dict__))
        self.assertEqual(OpenBowerSignalService(account_id=self.account_id).webhook_url_of(row), SIGNAL_URL)
        self.assertEqual(Secret.objects.get(id=row.secret_id).owner_kind, SecretOwnerKind.OPENBOWER_SIGNAL)

    def test_a_dry_run_reads_the_columns_and_saves_nothing(self) -> None:
        resp, get = self.post({"name": "Hiring leads", "webhook_url": SIGNAL_URL}, dry_run=True)
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertTrue(resp.json()["dry_run"])
        self.assertEqual(len(resp.json()["columns"]), 2)
        get.assert_called_once()
        self.assertFalse(OpenBowerSignal.objects.exists())
        self.assertFalse(Secret.objects.exists())

    def test_each_refusal_is_said_under_its_field_before_any_read_where_it_can_be(self) -> None:
        self.imported()
        other = SIGNAL_URL.replace("01SIGNAL", "01OTHER")
        cases = [
            ({"name": "Hiring leads", "webhook_url": other}, "name", "Another signal is named Hiring leads."),
            (
                {"name": "Copy", "webhook_url": SIGNAL_URL},
                "webhook_url",
                "This signal is already saved as Hiring leads.",
            ),
            ({"name": "Masked", "webhook_url": SHOWN}, "webhook_url", "Enter the webhook URL, not ***."),
            (
                {"name": "Not one", "webhook_url": "https://api.openbower.example.com/hooks/x"},
                "webhook_url",
                "This isn't a signal's webhook URL. Copy it from the signal's Webhook tab in OpenBower.",
            ),
            ({"name": "", "webhook_url": other}, "name", "Enter a name."),
            # FAILS (a 500: the column refuses it after the read) without the bound.
            (
                {"name": "Long", "webhook_url": SIGNAL_URL.replace("01SIGNAL", "x" * 129)},
                "webhook_url",
                "This isn't a signal's webhook URL. Copy it from the signal's Webhook tab in OpenBower.",
            ),
        ]
        for body, field, words in cases:
            with self.subTest(field=field, words=words):
                resp, get = self.post(body)
                self.assertEqual(resp.status_code, 400, resp.content)
                self.assertIn(words, resp.json()[field][0])
                # FAILS (OpenBower asked for a request that's refused anyway) if checked after the read.
                get.assert_not_called()
        self.assertEqual(OpenBowerSignal.objects.count(), 1)

    def test_what_openbower_answers_is_said_where_it_belongs(self) -> None:
        refused = httpx.Response(404, json={"detail": "no such signal"}, request=httpx.Request("GET", "x"))
        cases = [
            (refused, 400, "webhook_url", "Copy the signal's current URL from its Webhook tab in OpenBower"),
            (httpx.Response(503, request=httpx.Request("GET", "x")), 502, "detail", "Try again later."),
            (httpx.ConnectError("down"), 502, "detail", "OpenBower didn't answer"),
            (
                httpx.Response(200, text="<html>", request=httpx.Request("GET", "x")),
                400,
                "webhook_url",
                "This isn't a signal's webhook URL",
            ),
            # More columns than a signal keeps: not a signal's answer, nothing stored.
            (
                columns_answer(*((f"c_{n}", f"Column {n}", "text") for n in range(SIGNAL_COLUMNS_MAX + 1))),
                400,
                "webhook_url",
                "This isn't a signal's webhook URL",
            ),
            (columns_answer(("c_long", "x" * 256, "text")), 400, "webhook_url", "This isn't a signal's webhook URL"),
        ]
        for answer, code, key, words in cases:
            with self.subTest(code=code, words=words):
                resp, _get = self.post({"name": "Hiring leads", "webhook_url": SIGNAL_URL}, answer=answer)
                self.assertEqual(resp.status_code, code, resp.content)
                said = resp.json()[key]
                self.assertIn(words, said[0] if isinstance(said, list) else said)
        self.assertFalse(OpenBowerSignal.objects.exists())

    def test_a_url_the_policy_refuses_is_never_read(self) -> None:
        with self.settings(WEBHOOK_REQUIRE_HTTPS=True):
            resp, get = self.post({"name": "Plain", "webhook_url": SIGNAL_URL.replace("https://", "http://")})
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertIn("webhook_url", resp.json())
        get.assert_not_called()


class SignalReadTests(SignalApiCase):
    def test_the_list_is_newest_first_a_page_at_a_time_its_urls_masked(self) -> None:
        first = self.imported("One", SIGNAL_URL)
        second = self.imported("Two", SIGNAL_URL.replace("01SIGNAL", "01TWO"))
        page = self.client.get("/v1/openbower/signals?limit=1").json()
        self.assertEqual([item["id"] for item in page["items"]], [second["id"]])
        rest = self.client.get(f"/v1/openbower/signals?limit=1&after={page['next_cursor']}").json()
        self.assertEqual([item["id"] for item in rest["items"]], [first["id"]])
        self.assertIsNone(rest["next_cursor"])
        self.assertEqual(rest["items"][0]["webhook_url"], SHOWN)

    def test_another_account_s_signal_is_a_404(self) -> None:
        signal_id = self.imported()["id"]
        other = APIClient()
        other.force_authenticate(user=SignupOperation(email="other@example.com", password="Str0ng-Passw0rd!").run())
        for call in (other.get, other.delete):
            with self.subTest(call=call.__name__):
                self.assertEqual(call(f"/v1/openbower/signals/{signal_id}").status_code, 404)
        self.assertEqual(other.get("/v1/openbower/signals/not-an-id").status_code, 404)
        self.assertTrue(OpenBowerSignal.objects.filter(id=signal_id).exists())


class SignalWordsTests(SimpleTestCase):
    def test_every_setting_has_words_a_person_reads(self) -> None:
        # FAILS (a refusal led by a code name) when a setting has no words.
        for model in (OpenBowerSignalImport, OpenBowerSignalEdit):
            with self.subTest(model=model.__name__):
                self.assertEqual(sorted(set(model.model_fields) - set(model.FIELD_WORDS)), [])


class SignalThrottleTests(SimpleTestCase):
    def test_only_what_asks_openbower_is_throttled(self) -> None:
        for method, throttled in (("GET", False), ("POST", True), ("PATCH", True), ("DELETE", False)):
            with self.subTest(method=method):
                view = SignalDetailView()
                view.request = mock.Mock(method=method)
                scopes = [type(t).__name__ for t in view.get_throttles()]
                # FAILS (a read rate-limited, or a write that asks OpenBower not) if the methods drift.
                self.assertEqual("ScopedRateThrottle" in scopes, throttled)
        self.assertEqual(SignalDetailView.throttle_scope, "openbower_signal")


class SignalServiceScopeTests(SimpleTestCase):
    def test_it_needs_an_account(self) -> None:
        # FAILS (a service whose scope fails later, in a lazy lookup) without the guard.
        with self.assertRaises(ValueError):
            OpenBowerSignalService(account_id="")
