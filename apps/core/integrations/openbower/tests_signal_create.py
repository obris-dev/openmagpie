"""`POST /v1/openbower/signals`: a signal made in OpenBower with the
account's connection (its key sent, never shown or logged), then saved here
with the columns OpenBower made; refused before anything is made when the
name is taken or the connection can't be used, and said as possibly made
when OpenBower doesn't answer."""

import io
import logging
from typing import Any
from unittest import mock

import httpx
from django.test import TestCase
from rest_framework.test import APIClient

from accounts.services import AccountService
from auth_api.operations.signup import SignupOperation
from integrations.models import OpenBowerSignal
from integrations.openbower.services.signals import OpenBowerSignalService
from integrations.openbower.services.signals._service import _numbered
from integrations.testing import stored_connection
from openmagpie_schema.connection_refusals import ConnectionProblem
from vault.models import Secret

KEY = "obw_secret_key"
SERVER = "https://openbower.example.com"
TOKEN = "tok_made_ingest"
MADE_URL = f"https://api.openbower.example.com/v1/signals/01MADE/ingest/{TOKEN}"
BODY = {"name": "Hiring leads", "columns": [{"label": "Company", "type": "text"}, {"label": "Link", "type": "url"}]}


def made(sent: dict, *, sheet_id: str = "01MADE", url: str = MADE_URL) -> httpx.Response:
    """OpenBower's create answer: a key per column asked for."""
    columns = [
        {"key": "c_" + c["label"].lower(), "label": c["label"], "type": c["type"]} for c in sent["json"]["columns"]
    ]
    body = {"sheet": {"id": sheet_id, "label": sent["json"]["label"], "columns": columns}, "webhook_url": url}
    return httpx.Response(201, json=body, request=httpx.Request("POST", "x"))


class SignalCreateTests(TestCase):
    def setUp(self) -> None:
        user = SignupOperation(email="create@example.com", password="Str0ng-Passw0rd!").run()
        self.user_id = str(user.id)
        self.account_id = str(AccountService.Global.primary_account_id_for(user_id=self.user_id))
        self.client = APIClient()
        self.client.force_authenticate(user=user)
        self.connection = stored_connection(
            account_id=self.account_id, user_id=self.user_id, settings={"server_url": SERVER}, secrets={"api_key": KEY}
        )

    def create(self, body: dict[str, Any] = BODY, *, answer: Any = made, dry_run: bool = False):
        """POST a create, OpenBower's side faked by `answer` (a function of
        what was sent, a response, or an exception). Returns the response and
        what was sent; neither, nor the log, may carry the key or the token."""
        sent: dict = {}

        def fake_post(url, **kwargs):
            sent.update(url=url, **kwargs)
            if isinstance(answer, Exception):
                raise answer
            return answer if isinstance(answer, httpx.Response) else answer(sent)

        stream = io.StringIO()
        handler = logging.StreamHandler(stream)
        logger = logging.getLogger("integrations.openbower")
        logger.addHandler(handler)
        query = "?dry_run=true" if dry_run else ""
        try:
            with mock.patch("integrations.openbower.services.client._post", side_effect=fake_post):
                resp = self.client.post(f"/v1/openbower/signals{query}", body, format="json")
        finally:
            logger.removeHandler(handler)
        for secret in (KEY, TOKEN):
            self.assertNotIn(secret, resp.content.decode())
            self.assertNotIn(secret, stream.getvalue())
        return resp, sent

    def test_a_create_makes_the_signal_with_the_saved_key_and_saves_what_openbower_made(self) -> None:
        resp, sent = self.create()
        self.assertEqual(resp.status_code, 201, resp.content)
        self.assertEqual(sent["url"], SERVER + "/v1/signals")
        self.assertEqual(sent["headers"]["Authorization"], f"Bearer {KEY}")
        self.assertEqual(sent["json"]["label"], "Hiring leads")
        self.assertEqual(
            sent["json"]["columns"], [{"label": "Company", "type": "text"}, {"label": "Link", "type": "url"}]
        )
        body = resp.json()
        self.assertEqual(body["external_id"], "01MADE")
        self.assertEqual(body["webhook_url"], "https://api.openbower.example.com/***")
        self.assertEqual([c["key"] for c in body["columns"]], ["c_company", "c_link"])
        row = OpenBowerSignal.objects.get(id=body["id"])
        self.assertEqual(OpenBowerSignalService(account_id=self.account_id).webhook_url_of(row), MADE_URL)
        self.assertTrue(Secret.objects.filter(id=row.secret_id).exists())

    def test_a_dry_run_checks_the_name_and_connection_and_makes_nothing(self) -> None:
        resp, sent = self.create(dry_run=True)
        self.assertEqual(resp.status_code, 200, resp.content)
        body = resp.json()
        self.assertEqual((body["id"], body["external_id"], body["webhook_url"]), (None, None, None))
        self.assertEqual([(c["key"], c["label"]) for c in body["columns"]], [("", "Company"), ("", "Link")])
        self.assertEqual(sent, {})
        self.assertFalse(OpenBowerSignal.objects.exists())

    def test_a_name_taken_is_refused_before_anything_is_made(self) -> None:
        self.create()
        resp, sent = self.create()
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertEqual(resp.json()["name"], ["Another signal is named Hiring leads."])
        self.assertEqual(sent, {})

    def test_no_usable_connection_is_the_coded_409_and_makes_nothing(self) -> None:
        self.connection.delete()
        for dry_run in (True, False):
            with self.subTest(dry_run=dry_run):
                resp, sent = self.create(dry_run=dry_run)
                # FAILS (a preview that says it would work) if a dry run skips the connection.
                self.assertEqual(resp.status_code, 409, resp.content)
                self.assertEqual(resp.json()["error"], ConnectionProblem.MISSING)
                self.assertEqual(sent, {})

    def test_a_key_openbower_refuses_is_the_coded_409(self) -> None:
        resp, _sent = self.create(answer=httpx.Response(401, request=httpx.Request("POST", "x")))
        self.assertEqual(resp.status_code, 409, resp.content)
        self.assertEqual(resp.json()["kind"], "openbower")
        self.assertFalse(OpenBowerSignal.objects.exists())

    def test_no_answer_says_the_signal_may_exist_and_saves_nothing(self) -> None:
        for answer in (httpx.ReadTimeout("slow"), httpx.Response(503, request=httpx.Request("POST", "x"))):
            with self.subTest(answer=type(answer).__name__):
                resp, _sent = self.create(answer=answer)
                self.assertEqual(resp.status_code, 502, resp.content)
                # FAILS ("try again later") if a retry is invited that could make a second one.
                self.assertIn("check OpenBower before trying again", resp.json()["detail"])
                # Settings' own next step, after the shared call's fact.
                self.assertIn("If it's there, import it.", resp.json()["detail"])
        self.assertFalse(OpenBowerSignal.objects.exists())

    def test_an_answer_this_server_cant_read_says_it_was_made(self) -> None:
        cases = {
            "not a signal": httpx.Response(201, json={"x": 1}, request=httpx.Request("POST", "x")),
            "another signal's url": lambda sent: made(sent, url=MADE_URL.replace("01MADE", "01OTHER")),
            # Longer than a saved signal keeps: refused at the answer, not a
            # database error at the save. FAILS (a 500) without the bound.
            "an id too long": lambda sent: made(sent, sheet_id="X" * 129, url=MADE_URL.replace("01MADE", "X" * 129)),
            # A URL this server may not send to, as an import would refuse it.
            "a url the policy refuses": lambda sent: made(sent, url=MADE_URL.replace("https://", "http://")),
        }
        for name, answer in cases.items():
            with self.subTest(name), self.settings(WEBHOOK_REQUIRE_HTTPS=True):
                resp, _sent = self.create(answer=answer)
                self.assertEqual(resp.status_code, 502, resp.content)
                self.assertIn("OpenBower made the signal", resp.json()["detail"])
        self.assertFalse(OpenBowerSignal.objects.exists())

    def test_openbower_refusing_the_signal_says_why(self) -> None:
        refused = httpx.Response(400, json={"detail": "label too long"}, request=httpx.Request("POST", "x"))
        resp, _sent = self.create(answer=refused)
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertIn("label too long", resp.json()["detail"])

    def test_the_body_is_checked_before_anything_is_made(self) -> None:
        cases = [
            ({"name": "X", "columns": []}, "columns", "Add a column."),
            (
                {"name": "X", "columns": [{"label": "A", "type": "text"}, {"label": "a", "type": "url"}]},
                "columns",
                "Two columns are named a.",
            ),
            (
                {"name": "X", "columns": [{"label": " ", "type": "text"}]},
                "columns[0].label",
                "Enter the column's name.",
            ),
            # An import's body sent to the create: no columns, so refused there.
            ({"name": "X", "webhook_url": MADE_URL}, "columns", None),
        ]
        for body, key, words in cases:
            with self.subTest(key=key, words=words):
                resp, sent = self.create(body)
                self.assertEqual(resp.status_code, 400, resp.content)
                self.assertIn(key, resp.json())
                if words:
                    self.assertEqual(resp.json()[key], [words])
                self.assertEqual(sent, {})

    def _taken_meanwhile(self, name: str):
        """`_refuse_taken` passes its first check, then `name` is saved by
        someone else before the save: the race after the make."""
        checked = OpenBowerSignalService._refuse_taken
        calls: list[int] = []

        def first_check_passes(svc: OpenBowerSignalService, **kwargs: Any) -> None:
            calls.append(1)
            if len(calls) == 1:
                OpenBowerSignal.objects.create(
                    id=f"01TAKEN{len(calls)}",
                    user_id=self.user_id,
                    account_id=self.account_id,
                    name=name,
                    external_id=f"01ELSE{name[-1]}",
                    origin="https://x",
                    columns=[],
                    secret_id="s",
                )
                return
            checked(svc, **kwargs)

        return mock.patch.object(OpenBowerSignalService, "_refuse_taken", first_check_passes)

    def test_a_name_taken_after_the_make_saves_it_under_the_next_free_one(self) -> None:
        with self._taken_meanwhile("Hiring leads"):
            resp, sent = self.create()
        # FAILS (a refusal, the made signal left unsaved and a retry making a
        # second) if a taken name isn't worked around after the make.
        self.assertEqual(resp.status_code, 201, resp.content)
        self.assertEqual(resp.json()["name"], "Hiring leads 2")
        self.assertEqual(resp.json()["external_id"], "01MADE")
        self.assertTrue(sent)
        self.assertEqual(OpenBowerSignal.objects.filter(external_id="01MADE").count(), 1)
        self.assertEqual(Secret.objects.filter(owner_id=resp.json()["id"]).count(), 1)

    def test_a_numbered_name_is_cut_to_the_limit(self) -> None:
        self.assertEqual(_numbered("x" * 255, 2), "x" * 253 + " 2")
        self.assertEqual(_numbered("Hiring leads", 12), "Hiring leads 12")
