"""A filter or extract step runs on the account's LLM connection: the
default, its engine built from that connection; with none, the run is
ERRORED, saying so."""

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
