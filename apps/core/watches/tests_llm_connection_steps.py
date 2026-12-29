"""A filter or extract step runs on the account's LLM connection: the
default, its engine built from that connection; with none, the run is
ERRORED, saying so; and with none, such a step isn't saved."""

from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from accounts.services import AccountService
from auth_api.operations.signup import SignupOperation
from conf.test_runner import llm_checked
from engine import registry as engine_registry
from engine.connection_engine import ConnectionEngine
from engine.engines import EngineAddressBlocked, EngineRequestRejected, OpenAICompatEngine
from integrations.services import ConnectionService
from openmagpie_schema.connections import OpenAICompatSettings
from openmagpie_schema.watch_enums import WatchActionRunState
from sources.connectors.hackernews.payloads import HackerNewsFeedPayload
from watches import run_messages
from watches.actions._engine_action import rejected_words
from watches.actions.protocol import ActionItem
from watches.actions.semantic_filter import SemanticFilterAction
from watches.models import WatchAction

NO_LLM_WORDS = run_messages.NO_LLM_CONNECTION


def _account(email: str) -> tuple[APIClient, str, str]:
    user = SignupOperation(email=email, password="Str0ng-Passw0rd!").run()
    client = APIClient()
    client.force_authenticate(user=user)
    account_id = AccountService.Global.primary_account_id_for(user_id=str(user.id))
    assert account_id is not None
    return client, account_id, str(user.id)


def _connection(account_id: str, user_id: str) -> str:
    llm = OpenAICompatSettings(base_url="http://home.test/v1", default_model="m")
    return str(ConnectionService(account_id=account_id).seed(user_id=user_id, settings=llm).id)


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

    def test_a_connection_that_cant_be_used_errors_saying_so(self) -> None:
        llm = OpenAICompatSettings(base_url="http://192.168.1.5:11434/v1", default_model="m")
        ConnectionService(account_id=self.account_id).seed(user_id=self.user_id, settings=llm)
        made = self.client.post("/v1/watches", {"name": "W", "feed_ids": [], "actions": [FILTER]}, format="json")
        action = WatchAction.objects.get(id=made.json()["actions"][0]["id"])
        with override_settings(LLM_BLOCK_PRIVATE_IPS=True):
            result = SemanticFilterAction()._prepare(action, [_item()])
        self.assertEqual(getattr(result, "error", None), run_messages.LLM_CONNECTION_UNUSABLE)

    def test_a_call_refused_for_a_private_address_says_so(self) -> None:
        self.assertEqual(rejected_words(EngineAddressBlocked("blocked")), run_messages.LLM_ADDRESS_BLOCKED)
        self.assertEqual(
            rejected_words(EngineRequestRejected("401")), run_messages.engine_rejected(reasoning_effort_sent="")
        )

    def test_a_step_runs_on_the_accounts_connection(self) -> None:
        _connection(self.account_id, self.user_id)
        bound = engine_registry.engine_for(self.account_id, None)
        assert isinstance(bound, ConnectionEngine)
        engine = bound.engine
        assert isinstance(engine, OpenAICompatEngine)
        self.assertEqual((engine.base_url, engine.default_model), ("http://home.test/v1", "m"))


def _item() -> ActionItem:
    return ActionItem(
        data=HackerNewsFeedPayload.sample().model_dump(mode="json"),
        key="hn:1",
        source_label="hn",
        source_kind="hn_feed",
    )


FILTER = {"kind": "semantic_filter", "config": {"instructions": "x", "fetch_external_content": False}}
LOG = {"kind": "log", "config": {}}


class LLMStepSaveTests(TestCase):
    """A filter or extract step isn't saved on an account with no LLM
    connection (its every run would error); any other step is."""

    def setUp(self) -> None:
        self.client, self.account_id, self.user_id = _account("saves@example.com")
        checked = llm_checked()
        checked.start()
        self.addCleanup(checked.stop)

    def _watch(self, *actions: dict, dry_run: bool = False):
        url = "/v1/watches?dry_run=true" if dry_run else "/v1/watches"
        return self.client.post(url, {"name": "W", "feed_ids": [], "actions": list(actions)}, format="json")

    def test_a_watch_with_one_is_refused_under_the_step_and_the_dry_run_says_so_too(self) -> None:
        for dry_run in (False, True):
            with self.subTest(dry_run=dry_run):
                refused = self._watch(LOG, FILTER, dry_run=dry_run)
                self.assertEqual(refused.status_code, 400, refused.content)
                self.assertIn(NO_LLM_WORDS, str(refused.json()["actions"]["1"]))
        self.assertEqual(self._watch(LOG).status_code, 201)

    def test_with_a_connection_it_saves(self) -> None:
        _connection(self.account_id, self.user_id)
        self.assertEqual(self._watch(FILTER).status_code, 201)

    def test_adding_or_editing_one_is_refused(self) -> None:
        connection_id = _connection(self.account_id, self.user_id)
        made = self._watch(LOG, FILTER).json()
        svc = ConnectionService(account_id=self.account_id)
        svc.delete(svc.get(connection_id))
        added = self.client.post(f"/v1/watches/{made['id']}/actions", FILTER, format="json")
        self.assertEqual(added.status_code, 400, added.content)
        self.assertIn(NO_LLM_WORDS, str(added.json()))
        edited = self.client.put(f"/v1/actions/{made['actions'][1]['id']}", FILTER, format="json")
        self.assertEqual(edited.status_code, 400, edited.content)
        self.assertIn(NO_LLM_WORDS, str(edited.json()))
        self.assertEqual(
            self.client.put(f"/v1/actions/{made['actions'][0]['id']}", LOG, format="json").status_code, 200
        )
