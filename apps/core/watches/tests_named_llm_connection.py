"""A filter or Extract step that names its LLM connection (`connection_id`):
one of the account's (another account's, an OpenBower connection, or one
that isn't there refused at save), recorded as its resource; a save from a
client that can't see it refused rather than the step moved to the default;
its runs on that connection; a model it didn't list refused; and the
connection's Used by, watches and in-use delete."""

from typing import Any
from unittest import mock

from django.db import connection as db
from django.test import SimpleTestCase, TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from pydantic import ValidationError
from rest_framework.test import APIClient

from accounts.services import AccountService
from auth_api.operations.signup import SignupOperation
from engine import registry as engine_registry
from engine.connection_engine import ConnectionEngine
from engine.engines import OpenAICompatEngine
from integrations.models import Connection
from integrations.services import ConnectionService
from openmagpie_schema.connection_reports import LLM_REPORT_MODELS_MAX, LLMReport, llm_serves
from openmagpie_schema.connections import OpenAICompatSettings, OpenBowerSettings
from openmagpie_schema.resource_refusals import IN_USE_RESPONSES
from openmagpie_schema.watch import build_watch_action_input
from openmagpie_schema.watch_actions import SemanticFilterConfig
from openmagpie_schema.watch_enums import ActionResourceKind, WatchActionRunState
from watches import run_messages
from watches.actions.semantic_filter import SemanticFilterAction
from watches.models import Watch, WatchAction
from watches.services import WatchActionService
from watches.services.watches._step_input_checks import StepInputError
from watches.tests_llm_connection_steps import _item


def _account(email: str) -> tuple[APIClient, str, str]:
    user = SignupOperation(email=email, password="Str0ng-Passw0rd!").run()
    client = APIClient()
    client.force_authenticate(user=user)
    account_id = AccountService.Global.primary_account_id_for(user_id=str(user.id))
    assert account_id is not None
    return client, account_id, str(user.id)


def _llm(account_id: str, user_id: str, host: str, model: str = "m") -> str:
    llm = OpenAICompatSettings(base_url=f"http://{host}/v1", default_model=model)
    return str(ConnectionService(account_id=account_id).seed(user_id=user_id, settings=llm).id)


def _listed(connection_id: str, models: list[str]) -> None:
    """The connection's last check listed `models`."""
    report = LLMReport(available=True, reported_at=timezone.now(), models=models)
    Connection.objects.filter(id=connection_id).update(reported=report.model_dump(mode="json"))


def _filter(**config: Any) -> dict[str, Any]:
    return {"kind": "semantic_filter", "config": {"instructions": "x", "fetch_external_content": False, **config}}


class _Steps(TestCase):
    def setUp(self) -> None:
        self.client, self.account_id, self.user_id = _account("steps@example.com")
        self.home = _llm(self.account_id, self.user_id, "home.test")  # the default: the first
        self.lab = _llm(self.account_id, self.user_id, "lab.test", model="big")

    def _watch(self, *steps: dict[str, Any], name: str = "W", dry_run: bool = False) -> Any:
        url = "/v1/watches?dry_run=true" if dry_run else "/v1/watches"
        return self.client.post(url, {"name": name, "feed_ids": [], "actions": list(steps)}, format="json")


class StepConnectionSaveTests(_Steps):
    def test_a_step_names_one_of_the_accounts_connections(self) -> None:
        made = self._watch(_filter(connection_id=self.lab))
        self.assertEqual(made.status_code, 201, made.content)
        action = WatchAction.objects.get(id=made.json()["actions"][0]["id"])
        self.assertEqual((action.resource_kind, action.resource_id), ("llm_connection", self.lab))
        on_default = WatchAction.objects.get(id=self._watch(_filter()).json()["actions"][0]["id"])
        # A step on the default points at none: it moves with the default.
        self.assertEqual((on_default.resource_kind, on_default.resource_id), ("", ""))

    def test_one_that_isnt_an_llm_connection_of_the_account_is_refused(self) -> None:
        _, other_account, other_user = _account("other@example.com")
        theirs = _llm(other_account, other_user, "theirs.test")
        bower = OpenBowerSettings(server_url="https://openbower.example.com", api_key="k")
        openbower = str(ConnectionService(account_id=self.account_id).seed(user_id=self.user_id, settings=bower).id)
        for named in (theirs, openbower, "01NOSUCHCONNECTION00000000"):
            with self.subTest(named=named):
                refused = self._watch(_filter(connection_id=named))
                self.assertEqual(refused.status_code, 400, refused.content)
                self.assertIn(f"there's no LLM connection {named} in this account", str(refused.json()))

    def test_a_save_that_leaves_out_its_connection_is_refused(self) -> None:
        action_id = self._watch(_filter(connection_id=self.lab)).json()["actions"][0]["id"]
        old_client = {"kind": "semantic_filter", "config": {"instructions": "y"}}
        refused = self.client.put(f"/v1/actions/{action_id}", old_client, format="json")
        self.assertEqual(refused.status_code, 400, refused.content)
        self.assertIn("connection_id", str(refused.json()))
        self.assertEqual(WatchAction.objects.get(id=action_id).resource_id, self.lab)

    def test_a_run_passes_the_steps_connection_and_one_gone_says_so(self) -> None:
        action = WatchAction.objects.get(id=self._watch(_filter(connection_id=self.lab)).json()["actions"][0]["id"])
        with mock.patch.object(engine_registry, "engine_for", side_effect=engine_registry.engine_for) as engine_for:
            SemanticFilterAction()._prepare(action, [_item()])
        # FAILS if the run resolves the default instead of the step's connection.
        engine_for.assert_called_once_with(self.account_id, self.lab)
        Connection.objects.filter(id=self.lab).delete()  # gone outside the guarded delete
        result = SemanticFilterAction()._prepare(action, [_item()])
        self.assertEqual(getattr(result, "state", None), WatchActionRunState.ERRORED)
        self.assertEqual(getattr(result, "error", None), run_messages.LLM_CONNECTION_GONE)

    def test_a_run_uses_the_connection_it_names_else_the_default(self) -> None:
        for named, host in ((self.lab, "lab.test"), (None, "home.test")):
            with self.subTest(named=named):
                bound = engine_registry.engine_for(self.account_id, named)
                assert isinstance(bound, ConnectionEngine)
                engine = bound.engine
                assert isinstance(engine, OpenAICompatEngine)
                self.assertEqual(engine.base_url, f"http://{host}/v1")


class StepModelTests(_Steps):
    REFUSED = (
        "doesn't serve gpt-9: pick a model it serves, leave it empty for its default, "
        "or check the connection again if it serves it now"
    )

    def test_a_model_the_connection_listed_saves_and_one_it_didnt_is_refused(self) -> None:
        _listed(self.lab, ["big", "small"])
        listed = self._watch(_filter(connection_id=self.lab, engine={"model": "small"}))
        self.assertEqual(listed.status_code, 201, listed.content)
        for dry_run in (False, True):
            with self.subTest(dry_run=dry_run):
                refused = self._watch(_filter(connection_id=self.lab, engine={"model": "gpt-9"}), dry_run=dry_run)
                self.assertEqual(refused.status_code, 400, refused.content)
                # FAILS (201) if the step's model isn't checked against what its connection listed.
                self.assertIn(f"lab.test {self.REFUSED}", str(refused.json()["actions"]["0"]))

    def test_a_new_model_names_its_connection_and_an_older_step_without_one_still_saves(self) -> None:
        _listed(self.home, ["m"])
        refused = self._watch(_filter(engine={"model": "m"}))
        # FAILS (201) if a model can be picked without the connection it runs on.
        self.assertEqual(refused.status_code, 400, refused.content)
        self.assertIn("Pick the connection this model runs on", str(refused.json()))
        # Default (no model) follows the default; so does an older step saved with a model only.
        self.assertEqual(self._watch(_filter()).status_code, 201)
        step = self._watch(_filter(connection_id=self.home, engine={"model": "m"})).json()["actions"][0]
        action = WatchAction.objects.get(id=step["id"])
        action.config = {**action.config, "connection_id": None}
        action.save(update_fields=["config"])
        older = {"kind": "semantic_filter", "config": {**step["config"], "connection_id": None, "instructions": "y"}}
        self.assertEqual(self.client.put(f"/v1/actions/{step['id']}", older, format="json").status_code, 200)

    def test_adding_and_editing_a_step_are_checked_too(self) -> None:
        _listed(self.lab, ["big"])
        made = self._watch(_filter(connection_id=self.lab)).json()
        wrong = _filter(connection_id=self.lab, engine={"model": "gpt-9"})
        added = self.client.post(f"/v1/watches/{made['id']}/actions", wrong, format="json")
        self.assertEqual(added.status_code, 400, added.content)
        self.assertEqual(added.json()["config"], {"engine.model": [f"lab.test {self.REFUSED}"]})
        for url in (f"/v1/actions/{made['actions'][0]['id']}", f"/v1/actions/{made['actions'][0]['id']}?dry_run=true"):
            with self.subTest(url=url):
                edited = self.client.put(url, wrong, format="json")
                self.assertEqual(edited.status_code, 400, edited.content)
                self.assertIn(self.REFUSED, str(edited.json()))

    def test_a_name_without_a_tag_is_its_latest(self) -> None:
        _listed(self.lab, ["llama3:latest"])
        saved = self._watch(_filter(connection_id=self.lab, engine={"model": "llama3"}))
        # FAILS (400) if the step's check matches names differently from the connection's own check.
        self.assertEqual(saved.status_code, 201, saved.content)

    def test_a_step_nobody_changed_saves_after_its_model_drops_off_the_list(self) -> None:
        _listed(self.lab, ["big"])
        made = self._watch(_filter(connection_id=self.lab, engine={"model": "big"})).json()
        step = made["actions"][0]
        _listed(self.lab, ["small"])
        edit = {"kind": "semantic_filter", "config": {**step["config"], "instructions": "y"}}
        # FAILS (400 on engine.model) if an unchanged choice is checked again.
        self.assertEqual(self.client.put(f"/v1/actions/{step['id']}", edit, format="json").status_code, 200)
        whole = {"name": "Renamed", "feed_ids": [], "actions": [{"id": step["id"], **edit}]}
        self.assertEqual(self.client.put(f"/v1/watches/{made['id']}", whole, format="json").status_code, 200)
        moved = {**edit, "config": {**edit["config"], "engine": {"model": "gpt-9"}}}
        whole["actions"] = [{"id": step["id"], **moved}]
        refused = self.client.put(f"/v1/watches/{made['id']}", whole, format="json")
        self.assertEqual(refused.status_code, 400, refused.content)
        self.assertIn(self.REFUSED, str(refused.json()["actions"]["0"]))

    def test_a_whole_watch_dry_run_and_a_direct_chain_write_are_checked(self) -> None:
        _listed(self.lab, ["big"])
        bad = _filter(connection_id=self.lab, engine={"model": "gpt-9"})
        created = self._watch(bad, dry_run=True)
        self.assertEqual(created.status_code, 400, created.content)
        self.assertIn("engine.model", created.json()["actions"]["0"]["config"])
        made = self._watch(_filter(connection_id=self.lab, engine={"model": "big"})).json()
        whole = {"name": "W", "feed_ids": [], "actions": [bad]}
        edited = self.client.put(f"/v1/watches/{made['id']}?dry_run=true", whole, format="json")
        self.assertEqual(edited.status_code, 400, edited.content)
        self.assertIn("engine.model", edited.json()["actions"]["0"]["config"])
        watch = Watch.objects.get(id=made["id"])
        spec = build_watch_action_input(kind="semantic_filter", config=bad["config"])
        # FAILS if a write that skips the serializer (an import, a seed) skips the model check.
        with self.assertRaises(StepInputError):
            WatchActionService(account_id=self.account_id).replace_chain(
                path_id=str(watch.initial_path_id), actions=[spec]
            )

    def test_the_refusal_names_a_connection_that_does_serve_it(self) -> None:
        _listed(self.home, ["m"])
        _listed(self.lab, ["big"])
        refused = self._watch(_filter(connection_id=self.home, engine={"model": "big"}))
        self.assertEqual(refused.status_code, 400, refused.content)
        self.assertIn("(lab.test serves it)", str(refused.json()))

    def test_keeping_the_model_but_moving_its_connection_is_checked(self) -> None:
        _listed(self.home, ["big"])
        _listed(self.lab, ["small"])
        step = self._watch(_filter(connection_id=self.home, engine={"model": "big"})).json()["actions"][0]
        moved = {"kind": "semantic_filter", "config": {**step["config"], "connection_id": self.lab}}
        refused = self.client.put(f"/v1/actions/{step['id']}", moved, format="json")
        # FAILS (200) if the unchanged-choice check looks at the model alone.
        self.assertEqual(refused.status_code, 400, refused.content)
        self.assertIn("engine.model", refused.json()["config"])

    def test_any_model_saves_when_the_last_check_cant_say(self) -> None:
        cut_short = [f"m{i}" for i in range(LLM_REPORT_MODELS_MAX)]
        for listed in (None, [], cut_short):
            with self.subTest(listed=None if listed is None else len(listed)):
                if listed is not None:
                    _listed(self.lab, listed)
                saved = self._watch(_filter(connection_id=self.lab, engine={"model": "gpt-9"}))
                self.assertEqual(saved.status_code, 201, saved.content)


class StepConnectionUseTests(_Steps):
    def test_used_by_and_watches_list_the_watches_that_name_it(self) -> None:
        self._watch(_filter(connection_id=self.lab), _filter(connection_id=self.lab), name="Hiring")
        self._watch(_filter(), name="On the default")
        used = self.client.get(f"/v1/connections/{self.lab}/used-by").json()
        self.assertEqual((used["watch_count"], used["watches"][0]["step_count"]), (1, 2))
        watches = self.client.get(f"/v1/connections/{self.lab}/watches").json()
        self.assertEqual([w["name"] for w in watches["items"]], ["Hiring"])

    def test_the_defaults_used_by_counts_the_steps_that_follow_it(self) -> None:
        self._watch(_filter(connection_id=self.lab), name="Hiring")
        self._watch(_filter(), _filter(), name="On the default")
        used = self.client.get(f"/v1/connections/{self.home}/used-by").json()
        # FAILS (0) if a step on the default isn't counted as using it.
        self.assertEqual([(w["watch_name"], w["step_count"]) for w in used["watches"]], [("On the default", 2)])
        watches = self.client.get(f"/v1/connections/{self.home}/watches").json()
        self.assertEqual([w["name"] for w in watches["items"]], ["On the default"])

    def test_the_last_one_cant_be_deleted_while_steps_follow_it(self) -> None:
        self.assertEqual(self.client.delete(f"/v1/connections/{self.lab}").status_code, 204)
        self._watch(_filter(), name="On the default")
        refused = self.client.delete(f"/v1/connections/{self.home}")
        # FAILS (204) if the last LLM can go while its steps run on it.
        self.assertEqual(refused.status_code, 409, refused.content)
        body = refused.json()
        self.assertEqual(body["error"], "llm_connection_in_use")
        self.assertEqual(
            body["detail"],
            "Used in 1 watch (On the default). Add another LLM connection, make it the default and point "
            "the steps that name this one at it, or remove those steps, first.",
        )

    def test_the_default_with_others_left_is_refused_by_its_own_rule(self) -> None:
        self._watch(_filter(), name="On the default")
        refused = self.client.delete(f"/v1/connections/{self.home}")
        self.assertEqual(refused.status_code, 409, refused.content)
        # FAILS (llm_connection_in_use) if steps on the default hold it while another can be made the default.
        self.assertEqual(refused.json()["error"], "default_delete_refused")

    def test_a_step_on_the_default_locks_it_while_it_saves(self) -> None:
        with CaptureQueriesContext(db) as queries:
            self.assertEqual(self._watch(_filter()).status_code, 201)
        locks = [q["sql"] for q in queries.captured_queries if q["sql"].endswith("FOR NO KEY UPDATE")]
        # FAILS if a step naming no connection locks nothing, racing the last one's delete.
        self.assertTrue(any(self.home in sql for sql in locks), locks)

    def test_one_no_step_can_use_or_another_accounts_is_not_found(self) -> None:
        _, other_account, other_user = _account("other@example.com")
        theirs = _llm(other_account, other_user, "theirs.test")
        bower = OpenBowerSettings(server_url="https://openbower.example.com", api_key="k")
        openbower = str(ConnectionService(account_id=self.account_id).seed(user_id=self.user_id, settings=bower).id)
        for path in (f"{theirs}/used-by", f"{theirs}/watches", f"{openbower}/used-by", f"{openbower}/watches"):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(f"/v1/connections/{path}").status_code, 404)
        self.assertEqual(self.client.delete(f"/v1/connections/{theirs}").status_code, 404)
        self.assertTrue(Connection.objects.filter(id=theirs).exists())

    def test_every_resource_kind_has_its_in_use_refusal(self) -> None:
        self.assertEqual(set(IN_USE_RESPONSES), set(ActionResourceKind))

    def test_its_delete_is_refused_while_a_step_names_it_then_it_goes(self) -> None:
        made = self._watch(_filter(connection_id=self.lab), name="Hiring").json()
        refused = self.client.delete(f"/v1/connections/{self.lab}")
        self.assertEqual(refused.status_code, 409, refused.content)
        body = refused.json()
        self.assertEqual((body["error"], body["watch_count"]), ("llm_connection_in_use", 1))
        self.assertEqual(
            body["detail"],
            "Used in 1 watch (Hiring). Point the steps that run on it at another connection, or the default, first.",
        )
        on_default = _filter(connection_id=None)
        self.assertEqual(
            self.client.put(f"/v1/actions/{made['actions'][0]['id']}", on_default, format="json").status_code, 200
        )
        self.assertEqual(self.client.delete(f"/v1/connections/{self.lab}").status_code, 204)
        self.assertFalse(Connection.objects.filter(id=self.lab).exists())

    def test_the_default_rule_still_holds_for_one_no_step_names(self) -> None:
        refused = self.client.delete(f"/v1/connections/{self.home}")
        self.assertEqual(refused.status_code, 409, refused.content)
        self.assertEqual(refused.json()["error"], "default_delete_refused")


class ServedModelRuleTests(SimpleTestCase):
    """The schema's rules a save and a check share: `connection_id`'s shape
    and which model names a list serves."""

    def test_a_connection_id_is_a_short_id_without_a_nul(self) -> None:
        for bad in ("", "x" * 27, "a\x00b"):
            with self.subTest(bad=bad), self.assertRaises(ValidationError):
                SemanticFilterConfig(instructions="x", connection_id=bad)
        self.assertEqual(SemanticFilterConfig(instructions="x", connection_id="c1").connection_id, "c1")

    def test_a_name_without_a_tag_is_its_latest_and_no_other(self) -> None:
        self.assertTrue(llm_serves(["llama3:latest"], "llama3"))
        self.assertFalse(llm_serves(["llama3:latest"], "llama3:8b"))
        self.assertFalse(llm_serves(["llama3"], "llama3:latest"))

    def test_a_list_says_only_when_it_can(self) -> None:
        def says(count: int, model: str = "other") -> bool | None:
            report = LLMReport(available=True, reported_at=timezone.now(), models=[f"m{i}" for i in range(count)])
            return report.says_serves(model)

        self.assertIs(says(LLM_REPORT_MODELS_MAX - 1), False)
        self.assertIsNone(says(LLM_REPORT_MODELS_MAX))
        self.assertIsNone(says(0))
        # FAILS (False) if a step on the connection's default model could be refused.
        self.assertIsNone(says(3, ""))
