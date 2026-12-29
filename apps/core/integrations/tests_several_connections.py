"""An account keeps several LLM connections through `/v1/connections`, each
named, one the default: the first is the default, a name is needed and not
taken twice, making another the default moves it, the default can't be
unset or deleted while others are left (the last can go), a kind kept one of
takes no name or default, and `/v1/engines` lists them all, the default first,
as last checked."""

import dataclasses
from typing import Any
from unittest import mock

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from accounts.services import AccountService
from auth_api.operations.signup import SignupOperation
from integrations.models import Connection
from integrations.services import ConnectionService
from integrations.services._errors import DELETE_DEFAULT, KEEP_A_DEFAULT
from integrations.testing import LLM_CHECK_OK, llm_body, with_check
from openmagpie_schema.connection_kinds import CONNECTION_KINDS, ConnectionCardinality, keeps_a_default, keeps_several
from openmagpie_schema.connections import ConnectionKind

LAPTOP = "http://laptop.test:1234/v1"


class SeveralLLMConnectionTests(TestCase):
    def setUp(self) -> None:
        user = SignupOperation(email="several@example.com", password="Str0ng-Passw0rd!").run()
        account_id = AccountService.Global.primary_account_id_for(user_id=str(user.id))
        assert account_id is not None
        self.account_id: str = account_id
        self.client = APIClient()
        self.client.force_authenticate(user=user)

    def _send(self, method: str, path: str, body: dict[str, Any] | None, status: int) -> dict[str, Any]:
        with with_check(LLM_CHECK_OK):
            resp = getattr(self.client, method)(path, body, format="json")
        self.assertEqual(resp.status_code, status, resp.content)
        return resp.json() if resp.content else {}

    def _create(self, body: dict[str, Any], status: int = 201) -> dict[str, Any]:
        return self._send("post", "/v1/connections", body, status)

    def _defaults(self) -> list[str]:
        return [c.name for c in Connection.objects.filter(account_id=self.account_id, is_default=True)]

    def test_the_first_is_the_default_and_making_another_one_moves_it(self) -> None:
        first = self._create(llm_body())
        second = self._create(llm_body(url=LAPTOP, name="laptop"))
        self.assertEqual((first["is_default"], second["is_default"]), (True, False))
        moved = self._send(
            "put", f"/v1/connections/{second['id']}", {**llm_body(url=LAPTOP), "name": None, "is_default": True}, 200
        )
        self.assertEqual((moved["name"], moved["is_default"]), ("laptop", True))
        # FAILS if the old default isn't cleared in the same write.
        self.assertEqual(self._defaults(), ["laptop"])
        third = self._create({**llm_body(url="http://box.test:8080/v1", name="box"), "is_default": True})
        self.assertTrue(third["is_default"])
        self.assertEqual(self._defaults(), ["box"])

    def test_moving_the_default_locks_both_rows_in_id_order_first(self) -> None:
        self._create(llm_body())
        laptop = self._create(llm_body(url=LAPTOP, name="laptop"))["id"]
        with CaptureQueriesContext(connection) as queries:
            self._send(
                "put", f"/v1/connections/{laptop}", {**llm_body(url=LAPTOP), "name": None, "is_default": True}, 200
            )
        sql = [q["sql"] for q in queries.captured_queries]
        locks = [i for i, q in enumerate(sql) if q.endswith("ORDER BY 1 ASC FOR NO KEY UPDATE") and laptop in q]
        clears = [
            i
            for i, q in enumerate(sql)
            if q.startswith('UPDATE "integrations_connection"') and '"is_default" = false' in q
        ]
        # FAILS (no lock, or after the clear) if the old default is cleared before both rows are locked
        # in the order a step save locks them, which can deadlock with that save.
        self.assertTrue(locks and clears and locks[0] < clears[0], sql)
        self.assertIn('"is_default" OR', sql[locks[0]])  # the old default (home) as well as the new

    def test_the_first_is_the_default_even_sent_as_not(self) -> None:
        first = self._create({**llm_body(), "is_default": False})
        # FAILS (an account with an LLM connection and no default) if an
        # explicit false is taken as asked on the first.
        self.assertTrue(first["is_default"])
        self.assertFalse(self._create({**llm_body(url=LAPTOP, name="laptop"), "is_default": False})["is_default"])
        self.assertEqual(self._defaults(), ["ollama"])

    def test_a_name_is_needed_and_not_taken_twice(self) -> None:
        self._create(llm_body())
        nameless = self._create({**llm_body(url=LAPTOP), "name": "  "}, status=400)
        self.assertIn("Enter a name.", nameless["name"][0])
        taken = self._create(llm_body(url=LAPTOP), status=400)
        self.assertIn('Another LLM connection is named "ollama"', taken["name"][0])

    def test_the_default_cant_be_unset_or_deleted_while_others_are_left_and_the_last_can_go(self) -> None:
        first = self._create(llm_body())
        second = self._create(llm_body(url=LAPTOP, name="laptop"))
        unset = self._send("put", f"/v1/connections/{first['id']}", {**llm_body(), "is_default": False}, 400)
        self.assertEqual(unset["is_default"], [KEEP_A_DEFAULT])
        refused = self._send("delete", f"/v1/connections/{first['id']}", None, 409)
        # FAILS (a client can't tell it from a lost race, also 409) without its code.
        self.assertEqual(refused, {"error": "default_delete_refused", "detail": DELETE_DEFAULT})
        self._send("delete", f"/v1/connections/{second['id']}", None, 204)
        self._send("delete", f"/v1/connections/{first['id']}", None, 204)
        self.assertFalse(Connection.objects.filter(account_id=self.account_id).exists())

    def test_a_kind_kept_one_of_takes_no_name_or_default(self) -> None:
        bower = {"kind": "openbower", "settings": {"server_url": "https://openbower.example.com", "api_key": "k"}}
        for extra, field in (({"name": "mine"}, "name"), ({"is_default": True}, "is_default")):
            with self.subTest(extra=extra):
                self.assertIn(field, self._create({**bower, **extra}, status=400))

    def test_the_step_runs_on_the_default(self) -> None:
        self._create(llm_body())
        second = self._create(llm_body(url=LAPTOP, name="laptop"))
        svc = ConnectionService(account_id=self.account_id)
        self.assertEqual(getattr(svc.usable_llm(None).settings, "base_url", None), "http://ollama.test:11434/v1")
        self._send(
            "put", f"/v1/connections/{second['id']}", {**llm_body(url=LAPTOP, name="laptop"), "is_default": True}, 200
        )
        self.assertEqual(getattr(svc.usable_llm(None).settings, "base_url", None), LAPTOP)

    def test_engines_lists_them_all_the_default_first_as_their_saves_checked_them(self) -> None:
        self._create(llm_body())
        second = self._create({**llm_body(url=LAPTOP, name="laptop"), "is_default": True})
        with mock.patch("integrations.services._connection._report.ConnectionCheckOperation") as checked:
            body = self.client.get("/v1/engines").json()
        # FAILS if listing calls any connection's server.
        checked.assert_not_called()
        self.assertEqual([i["name"] for i in body["items"]], ["laptop", "ollama"])
        self.assertEqual([i["available_models"] for i in body["items"]], [["m1", "m2"], ["m1", "m2"]])
        self.assertEqual(body["default_connection_id"], second["id"])

    def test_a_create_past_the_kinds_limit_is_refused(self) -> None:
        capped = dataclasses.replace(CONNECTION_KINDS[ConnectionKind.LLM], limit=2)
        with mock.patch.dict(CONNECTION_KINDS, {ConnectionKind.LLM: capped}):
            self._create(llm_body())
            self._create(llm_body(url=LAPTOP, name="laptop"))
            refused = self._create(llm_body(url="http://box.test:8080/v1", name="box"), status=400)
        self.assertEqual(
            refused["kind"], ["You have 2 LLM connections, the most an account can keep. Delete one first."]
        )

    def test_one_sent_with_no_name_is_named_for_its_host(self) -> None:
        unnamed = {k: v for k, v in llm_body().items() if k != "name"}
        first = self._create(unnamed)
        second = self._create(unnamed)
        # FAILS (a 400 asking for a name) if a create with no name isn't named for its host.
        self.assertEqual([first["name"], second["name"]], ["ollama.test:11434", "ollama.test:11434 2"])

    def test_a_kind_kept_several_without_a_default_names_each_and_has_none(self) -> None:
        no_default = dataclasses.replace(
            CONNECTION_KINDS[ConnectionKind.LLM], cardinality=ConnectionCardinality.SEVERAL
        )
        with mock.patch.dict(CONNECTION_KINDS, {ConnectionKind.LLM: no_default}):
            first = self._create(llm_body())
            self.assertIn("Enter a name.", self._create({**llm_body(url=LAPTOP), "name": ""}, status=400)["name"][0])
            refused = self._create({**llm_body(url=LAPTOP, name="laptop"), "is_default": True}, status=400)
            self._send("delete", f"/v1/connections/{first['id']}", None, 204)
        # FAILS if the first is made the default (or one can be) for a kind that keeps none.
        self.assertFalse(first["is_default"])
        self.assertIn("is_default", refused)

    def test_every_kind_has_an_entry_and_each_cardinality_means_what_it_says(self) -> None:
        self.assertEqual(set(CONNECTION_KINDS), set(ConnectionKind))
        means = {
            ConnectionCardinality.ONE: (False, False),
            ConnectionCardinality.SEVERAL: (True, False),
            ConnectionCardinality.SEVERAL_WITH_DEFAULT: (True, True),
        }
        self.assertEqual(set(means), set(ConnectionCardinality))
        kind = ConnectionKind.LLM
        for cardinality, (several, default) in means.items():
            spec = dataclasses.replace(CONNECTION_KINDS[kind], cardinality=cardinality)
            with self.subTest(cardinality=cardinality), mock.patch.dict(CONNECTION_KINDS, {kind: spec}):
                self.assertEqual((keeps_several(kind), keeps_a_default(kind)), (several, default))
