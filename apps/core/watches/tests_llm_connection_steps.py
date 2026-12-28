"""A filter or extract step on an LLM connection: pinned to one of the
account's (another account's, or one that isn't there, refused at save), or
on the default when it names none; a save from a client that can't see the
pin refused rather than the step moved; and a run on no connection ERRORED,
saying so."""

from typing import Any

from django.test import TestCase
from rest_framework.test import APIClient

from accounts.services import AccountService
from auth_api.operations.signup import SignupOperation
from engine import registry as engine_registry
from engine.engines import OpenAICompatEngine
from integrations.services import ConnectionService
from openmagpie_schema.connections import OpenAICompatSettings
from openmagpie_schema.watch_enums import WatchActionRunState
from sources.connectors.hackernews.payloads import HackerNewsFeedPayload
from watches.actions.protocol import ActionItem
from watches.actions.semantic_filter import SemanticFilterAction
from watches.models import WatchAction


def _account(email: str) -> tuple[APIClient, str, str]:
    user = SignupOperation(email=email, password="Str0ng-Passw0rd!").run()
    client = APIClient()
    client.force_authenticate(user=user)
    account_id = AccountService.Global.primary_account_id_for(user_id=str(user.id))
    assert account_id is not None
    return client, account_id, str(user.id)


def _connection(account_id: str, user_id: str, name: str) -> str:
    llm = OpenAICompatSettings(base_url=f"http://{name.lower()}.test/v1", default_model="m")
    return str(ConnectionService(account_id=account_id).seed(user_id=user_id, name=name, settings=llm).id)


class LLMConnectionStepTests(TestCase):
    def setUp(self) -> None:
        self.client, self.account_id, self.user_id = _account("steps@example.com")
        self.home = _connection(self.account_id, self.user_id, "Home")

    def _watch(self, config: dict[str, Any]) -> Any:
        step = {"kind": "semantic_filter", "config": {"instructions": "x", **config}}
        return self.client.post("/v1/watches", {"name": "W", "feed_ids": [], "actions": [step]}, format="json")

    def test_a_step_pins_one_of_the_accounts_connections(self) -> None:
        made = self._watch({"connection_id": self.home})
        self.assertEqual(made.status_code, 201, made.content)
        action = WatchAction.objects.get(id=made.json()["actions"][0]["id"])
        self.assertEqual((action.resource_kind, action.resource_id), ("llm_connection", self.home))

    def test_another_accounts_connection_is_refused(self) -> None:
        _, other_account, other_user = _account("other@example.com")
        theirs = _connection(other_account, other_user, "Theirs")
        refused = self._watch({"connection_id": theirs})
        self.assertEqual(refused.status_code, 400, refused.content)
        self.assertIn("no LLM connection", str(refused.json()))

    def test_a_save_that_leaves_out_its_pin_is_refused(self) -> None:
        made = self._watch({"connection_id": self.home}).json()
        action_id = made["actions"][0]["id"]
        url = f"/v1/actions/{action_id}"
        resp = self.client.put(url, {"kind": "semantic_filter", "config": {"instructions": "y"}}, format="json")
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertIn("connection_id", str(resp.json()))


class LLMConnectionRunTests(TestCase):
    def setUp(self) -> None:
        self.client, self.account_id, self.user_id = _account("runs@example.com")
        self.addCleanup(engine_registry.register, None)

    def test_no_connection_errors_saying_so(self) -> None:
        step = {"kind": "semantic_filter", "config": {"instructions": "x", "fetch_external_content": False}}
        made = self.client.post("/v1/watches", {"name": "W", "feed_ids": [], "actions": [step]}, format="json")
        action = WatchAction.objects.get(id=made.json()["actions"][0]["id"])
        result = SemanticFilterAction()._prepare(action, [_item()])
        self.assertEqual(getattr(result, "state", None), WatchActionRunState.ERRORED)
        self.assertEqual(getattr(result, "error", None), "This account has no LLM connection to run it on.")

    def test_a_step_runs_on_its_pin_else_the_default(self) -> None:
        home = _connection(self.account_id, self.user_id, "Home")
        away = _connection(self.account_id, self.user_id, "Away")
        on_default = engine_registry.engine_for(self.account_id, None)
        on_pin = engine_registry.engine_for(self.account_id, away)
        assert isinstance(on_default, OpenAICompatEngine) and isinstance(on_pin, OpenAICompatEngine)
        self.assertEqual((on_default.base_url, on_pin.base_url), ("http://home.test/v1", "http://away.test/v1"))
        self.assertNotEqual(home, away)


def _item() -> ActionItem:
    return ActionItem(
        data=HackerNewsFeedPayload.sample().model_dump(mode="json"),
        key="hn:1",
        source_label="hn",
        source_kind="hn_feed",
    )
