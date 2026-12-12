"""`GET /v1/engines`: each engine's status, and which one a step that names no
engine uses (`default_kind`), so a client never assumes there's only one."""

from unittest import mock

from django.test import TestCase
from rest_framework.test import APIClient

from auth_api.operations.signup import SignupOperation
from engine import registry
from openmagpie_schema.engine import EngineStatus


class EngineListViewTests(TestCase):
    def setUp(self) -> None:
        self.client = APIClient()
        self.client.force_authenticate(
            user=SignupOperation(email="engines@example.com", password="Str0ng-Passw0rd!").run()
        )

    def test_names_the_engine_an_empty_kind_resolves_to(self) -> None:
        status = EngineStatus(kind=registry.DEFAULT_KIND, default_model="m1", available=True, available_models=["m1"])
        # The status call would reach the upstream; the answer is canned.
        with mock.patch.object(registry.get(""), "status", return_value=status):
            resp = self.client.get("/v1/engines")
        self.assertEqual(resp.status_code, 200, resp.content)
        body = resp.json()
        self.assertEqual(body["default_kind"], registry.get("").kind)
        self.assertEqual([item["kind"] for item in body["items"]], [body["default_kind"]])
