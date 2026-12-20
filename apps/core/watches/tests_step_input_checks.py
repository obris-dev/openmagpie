"""A step's input map may name another step's output (`{"step": <id>, "field":
<name>}`): every save checks it names a step of the watch with that output,
wherever it sits (no ordering rule), and a step another one takes outputs
from can't be removed or lose that field. The checks read the chain in
Python, never the stored configs by query."""

from collections.abc import Mapping
from typing import Any, ClassVar

import ulid
from django.test import SimpleTestCase, TestCase
from rest_framework.test import APIClient

from auth_api.operations.signup import SignupOperation
from feeds.models import Feed, Source
from openmagpie_schema.watch_actions import BowerConfig, WebhookConfig
from watches.models import Watch, WatchAction
from watches.policy import outdated_client_refusal
from watches.registry import check_config_class, get_config_class, known_kinds, load_config
from watches.services.watches._step_input_checks import check_edit

URL = "https://h.example.com/x"


def _extract(*names: str) -> dict[str, Any]:
    return {"kind": "extract", "config": {"fields": [{"name": n, "description": f"the {n}"} for n in names]}}


def _webhook(fields: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"kind": "webhook", "config": {"url": URL, "fields": fields or {}}}


class StepInputCheckTests(TestCase):
    def setUp(self) -> None:
        self.user = SignupOperation(email="stepinputs@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        resp = self.client.post(
            "/v1/watches", {"name": "w", "feed_ids": [], "actions": [_extract("company", "role")]}, format="json"
        )
        self.assertEqual(resp.status_code, 201, resp.content)
        self.watch_id = resp.json()["id"]
        self.extract_id = resp.json()["actions"][0]["id"]

    def _add(self, step: dict[str, Any]):
        return self.client.post(f"/v1/watches/{self.watch_id}/actions", step, format="json")

    def _ref(self, field: str, step: str | None = None) -> dict[str, str]:
        return {"step": step or self.extract_id, "field": field}

    def _put_watch(self, actions: list[dict[str, Any]]):
        body = {"name": "w", "feed_ids": [], "actions": actions}
        return self.client.put(f"/v1/watches/{self.watch_id}", body, format="json")

    def test_a_delivery_takes_a_field_another_step_gives(self) -> None:
        resp = self._add(_webhook({"title": "title", "who": self._ref("company")}))
        self.assertEqual(resp.status_code, 201, resp.content)
        self.assertEqual(resp.json()["action"]["config"]["fields"]["who"], self._ref("company"))

    def test_refuses_a_field_the_step_does_not_give_under_its_key(self) -> None:
        resp = self._add(_webhook({"pay": self._ref("salary")}))
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertEqual(resp.json(), {"config": {"fields.pay": ["Step 1 (extract) has no field 'salary'"]}})

    def test_refuses_a_step_not_in_the_watch(self) -> None:
        resp = self._add(_webhook({"who": self._ref("company", step="01J00000000000000000000000")}))
        self.assertEqual(resp.status_code, 400, resp.content)
        # Says what's wrong, not the id it was sent.
        self.assertEqual(resp.json()["config"]["fields.who"], ["takes 'company' from a step that isn't in this watch"])

    def test_a_step_cant_take_its_own_output(self) -> None:
        webhook_id = self._add(_webhook()).json()["action"]["id"]
        resp = self.client.put(
            f"/v1/actions/{webhook_id}", _webhook({"me": self._ref("x", step=webhook_id)}), format="json"
        )
        self.assertEqual(resp.json(), {"config": {"fields.me": ["a step can't take its own output"]}})

    def test_refuses_a_bower_column_the_same_way(self) -> None:
        resp = self._add({"kind": "bower", "config": {"url": URL, "columns": {"c_pay": self._ref("salary")}}})
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertIn("columns.c_pay", resp.json()["config"])

    def test_a_dry_run_add_is_checked_too(self) -> None:
        resp = self.client.post(
            f"/v1/watches/{self.watch_id}/actions?dry_run=true", _webhook({"pay": self._ref("x")}), format="json"
        )
        self.assertEqual(resp.status_code, 400, resp.content)

    def test_a_step_taken_from_cannot_be_removed_until_nothing_takes_from_it(self) -> None:
        webhook_id = self._add(_webhook({"who": self._ref("company")})).json()["action"]["id"]
        resp = self.client.delete(f"/v1/actions/{self.extract_id}")
        self.assertEqual(resp.status_code, 409, resp.content)
        # Its own code and the steps in the way: not the retryable 409.
        self.assertEqual(
            resp.json(),
            {
                "error": "step_in_use",
                "detail": "Step 2 (webhook) takes values from this step; change it first",
                "steps": [{"id": webhook_id, "rank": 1, "kind": "webhook"}],
            },
        )
        self.assertTrue(WatchAction.objects.filter(id=self.extract_id).exists())
        self.assertEqual(self.client.delete(f"/v1/actions/{webhook_id}").status_code, 204)
        self.assertEqual(self.client.delete(f"/v1/actions/{self.extract_id}").status_code, 204)

    def test_removing_closes_the_rank_gap(self) -> None:
        self._add(_webhook())
        self._add(_webhook())
        first_webhook = WatchAction.objects.get(path_id__isnull=False, rank=1)
        self.assertEqual(self.client.delete(f"/v1/actions/{first_webhook.id}").status_code, 204)
        ranks = list(WatchAction.objects.order_by("rank").values_list("rank", flat=True))
        self.assertEqual(ranks, [0, 1])

    def test_an_edit_cannot_drop_a_field_another_step_takes(self) -> None:
        self._add(_webhook({"who": self._ref("company")}))
        resp = self.client.put(f"/v1/actions/{self.extract_id}", _extract("role"), format="json")
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertEqual(resp.json(), {"config": ["Step 2 (webhook) takes a field this edit removes; change it first"]})
        # Keeping the mapped field is fine.
        resp = self.client.put(f"/v1/actions/{self.extract_id}", _extract("company", "pay"), format="json")
        self.assertEqual(resp.status_code, 200, resp.content)

    def test_a_nul_in_a_map_is_refused_not_a_server_error(self) -> None:
        for fields in ({"w\u0000ho": "title"}, {"who": "tit\u0000le"}, {"who": self._ref("comp\u0000any")}):
            self.assertEqual(self._add(_webhook(fields)).status_code, 400, fields)

    def test_another_steps_output_pasted_as_text_is_refused(self) -> None:
        # It would name no item field, so the key would be left out of every send.
        resp = self._add(_webhook({"who": '{"step": "01J00000000000000000000000", "field": "company"}'}))
        self.assertEqual(resp.status_code, 400, resp.content)

    def test_a_bad_map_entry_is_named(self) -> None:
        resp = self._add(_webhook({"k" * 70: "title"}))
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertIn(f"fields.{'k' * 70}.[key]", resp.json()["config"])  # at the entry, not the map
        resp = self._add({"kind": "bower", "config": {"url": URL, "columns": {"c_title": ""}}})
        self.assertIn("columns.c_title.item_field", resp.json()["config"])

    def test_a_problem_stored_elsewhere_blocks_no_other_change(self) -> None:
        # A step left taking from a step that's gone (written straight to the row).
        broken_id = self._add(_webhook()).json()["action"]["id"]
        WatchAction.objects.filter(id=broken_id).update(
            config={"url": URL, "fields": {"who": self._ref("company", step="01J00000000000000000000000")}}
        )
        self.assertEqual(self._add(_webhook({"title": "title"})).status_code, 201)
        resp = self.client.put(f"/v1/actions/{self.extract_id}", _extract("company", "pay"), format="json")
        self.assertEqual(resp.status_code, 200, resp.content)

    def test_a_field_the_step_never_gave_isnt_one_an_edit_removes(self) -> None:
        # A step left taking a field the extract never had (the accepted race).
        broken_id = self._add(_webhook()).json()["action"]["id"]
        WatchAction.objects.filter(id=broken_id).update(config={"url": URL, "fields": {"pay": self._ref("salary")}})
        resp = self.client.put(f"/v1/actions/{self.extract_id}", _extract("company", "role"), format="json")
        self.assertEqual(resp.status_code, 200, resp.content)

    def test_an_edit_names_only_the_steps_it_breaks(self) -> None:
        self._add(_webhook({"who": self._ref("company")}))
        self._add(_webhook({"what": self._ref("role")}))
        resp = self.client.put(f"/v1/actions/{self.extract_id}", _extract("company"), format="json")
        self.assertEqual(resp.json(), {"config": ["Step 3 (webhook) takes a field this edit removes; change it first"]})

    def test_an_edit_of_the_delivery_is_checked_at_its_own_value(self) -> None:
        webhook_id = self._add(_webhook({"who": self._ref("company")})).json()["action"]["id"]
        resp = self.client.put(f"/v1/actions/{webhook_id}", _webhook({"who": self._ref("nope")}), format="json")
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertIn("fields.who", resp.json()["config"])

    def test_a_whole_watch_save_dropping_the_step_is_refused_at_the_delivery(self) -> None:
        resp = self._put_watch([_webhook({"who": self._ref("company")})])
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertIn("fields.who", resp.json()["actions"]["0"]["config"])
        self.assertTrue(WatchAction.objects.filter(id=self.extract_id).exists())

    def test_order_does_not_matter_a_delivery_may_come_first(self) -> None:
        extract = {**_extract("company", "role"), "id": self.extract_id}
        resp = self._put_watch([_webhook({"who": self._ref("company")}), extract])
        self.assertEqual(resp.status_code, 200, resp.content)

    def test_a_create_mapping_a_step_is_refused_before_the_watch_is_made(self) -> None:
        before = Watch.objects.count()
        body = {"name": "w2", "feed_ids": [], "actions": [_extract("company"), _webhook({"who": self._ref("company")})]}
        resp = self.client.post("/v1/watches", body, format="json")
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertIn("fields.who", resp.json()["actions"]["1"]["config"])
        self.assertEqual(Watch.objects.count(), before)


class OutdatedClientTests(TestCase):
    """A client older than input maps can't see a step's `fields`, so its save
    leaves the key out: refused, never the map dropped. Current clients always
    send the key (`{}` when empty)."""

    def setUp(self) -> None:
        self.user = SignupOperation(email="stepinputsold@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        resp = self.client.post(
            "/v1/watches", {"name": "w", "feed_ids": [], "actions": [_extract("company", "role")]}, format="json"
        )
        self.watch_id = resp.json()["id"]
        self.extract_id = resp.json()["actions"][0]["id"]
        self.webhook_id = self._add(_webhook({"who": self._ref("company")})).json()["action"]["id"]

    _add = StepInputCheckTests._add
    _ref = StepInputCheckTests._ref
    _put_watch = StepInputCheckTests._put_watch

    def _old_client_webhook(self) -> dict[str, Any]:
        return {"kind": "webhook", "config": {"url": URL, "include_fields": []}}  # no `fields` key

    def test_an_edit_without_the_map_is_refused_and_the_map_kept(self) -> None:
        resp = self.client.put(f"/v1/actions/{self.webhook_id}", self._old_client_webhook(), format="json")
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertEqual(resp.json()["error"], "client_outdated")
        self.assertIn("This step leaves out its saved `fields`", resp.json()["detail"])
        self.assertEqual(WatchAction.objects.get(id=self.webhook_id).config["fields"], {"who": self._ref("company")})

    def test_a_whole_watch_save_without_the_map_is_refused(self) -> None:
        extract = {**_extract("company", "role"), "id": self.extract_id}
        resp = self._put_watch([extract, {**self._old_client_webhook(), "id": self.webhook_id}])
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertEqual(resp.json()["error"], "client_outdated")
        self.assertIn("Step 2 (webhook) leaves out its saved `fields`", resp.json()["detail"])

    def test_a_map_the_kind_requires_is_left_to_its_own_check(self) -> None:
        # OpenBower's `columns` is required: a save without it is "required", not "upgrade".
        saved = {"url": URL, "columns": {"c_title": "title"}}
        self.assertIsNone(outdated_client_refusal("Step 1 (bower)", BowerConfig, saved, {"url": URL}))
        self.assertIsNotNone(outdated_client_refusal("Step 1 (webhook)", WebhookConfig, {"fields": {"a": "title"}}, {}))

    def test_sending_the_key_empty_clears_the_map(self) -> None:
        resp = self.client.put(f"/v1/actions/{self.webhook_id}", _webhook({}), format="json")
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(WatchAction.objects.get(id=self.webhook_id).config["fields"], {})

    def test_a_step_with_no_map_saves_without_the_key(self) -> None:
        plain_id = self._add(_webhook()).json()["action"]["id"]
        resp = self.client.put(f"/v1/actions/{plain_id}", self._old_client_webhook(), format="json")
        self.assertEqual(resp.status_code, 200, resp.content)


class StepInputsEndpointTests(TestCase):
    def setUp(self) -> None:
        self.user = SignupOperation(email="stepinputsapi@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        actions = [_extract("company", "role"), _webhook(), _extract("pay")]
        resp = self.client.post("/v1/watches", {"name": "w", "feed_ids": [], "actions": actions}, format="json")
        self.assertEqual(resp.status_code, 201, resp.content)
        self.watch_id = resp.json()["id"]
        self.ids = [action["id"] for action in resp.json()["actions"]]

    def test_its_older_path_still_answers(self) -> None:
        # A CLI installed before the rename asks `/inputs`.
        older = self.client.get(f"/v1/actions/{self.ids[1]}/inputs")
        self.assertEqual(
            (older.status_code, older.json()), (200, self.client.get(f"/v1/actions/{self.ids[1]}/fields").json())
        )

    def test_lists_every_other_step_with_outputs_wherever_it_sits(self) -> None:
        resp = self.client.get(f"/v1/actions/{self.ids[1]}/fields")
        self.assertEqual(resp.status_code, 200, resp.content)
        body = resp.json()
        self.assertEqual(body["item"], [])  # no feeds yet: no item fields
        # Step 2 (the one asking) runs before the last Extract: that one runs after it.
        self.assertEqual(
            [(step["step"], step["rank"], step["kind"], step["fields"], step["runs_after"]) for step in body["steps"]],
            [(self.ids[0], 0, "extract", ["company", "role"], False), (self.ids[2], 2, "extract", ["pay"], True)],
        )
        self.assertEqual(body["steps"][1]["outputs"], [{"field": "pay", "label": "Pay", "column_type": None}])

    def test_lists_every_item_field_the_watchs_sources_declare_not_only_cell_ones(self) -> None:
        # An RSS source's items carry `categories` (a list): a webhook can send
        # it, so the inputs list it, though an OpenBower cell can't hold it.
        feed = Feed.objects.create(account_id=self._account_id(), user_id=str(self.user.id), name="f", kind="curated")
        Source.objects.create(
            id=ulid.ulid(),
            account_id=self._account_id(),
            feed_id=str(feed.id),
            kind="rss",
            spec={"kind": "rss", "url": "https://blog.example.com/rss"},
            spec_hash="h1",
        )
        resp = self.client.patch(f"/v1/watches/{self.watch_id}", {"feed_ids": [str(feed.id)]}, format="json")
        self.assertEqual(resp.status_code, 200, resp.content)
        fields = [option["field"] for option in self.client.get(f"/v1/actions/{self.ids[1]}/fields").json()["item"]]
        self.assertEqual(fields[:3], ["title", "content", "url"])  # the shared ones lead
        self.assertIn("categories", fields)
        self.assertNotIn("external_id", fields)  # plumbing, not content
        # An OpenBower step is offered only what a cell can hold.
        bower = {"kind": "bower", "config": {"url": URL, "columns": {"c_title": "title"}}}
        bower_id = self.client.post(f"/v1/watches/{self.watch_id}/actions", bower, format="json").json()["action"]["id"]
        cells = [option["field"] for option in self.client.get(f"/v1/actions/{bower_id}/fields").json()["item"]]
        self.assertIn("title", cells)
        self.assertNotIn("categories", cells)

    def _account_id(self) -> str:
        return str(Watch.objects.get(id=self.watch_id).account_id)

    def test_another_accounts_step_is_not_found(self) -> None:
        other = SignupOperation(email="stepinputsother@example.com", password="Str0ng-Passw0rd!").run()
        client = APIClient()
        client.force_authenticate(user=other)
        self.assertEqual(client.get(f"/v1/actions/{self.ids[1]}/fields").status_code, 404)


class CheckEditServiceTests(TestCase):
    """`check_edit` straight on the service, for what an API test can't stage."""

    def test_an_edit_of_a_step_removed_meanwhile_returns_quietly(self) -> None:
        # The step being edited is gone from the chain it reads (removed between
        # its load and this check): nothing to judge, and no crash.
        config = load_config(WatchAction(kind="webhook", config={"url": URL, "fields": {}}))
        step = WatchAction(id="01J00000000000000000000001", kind="webhook", config={})
        check_edit([], step, config)


class InputsAndOutputsShapeTests(SimpleTestCase):
    """A kind's inputs and outputs fit together: checked for a plugin's kind as
    it registers, and here for every built-in one (which pins each
    `INPUT_MAP_FIELD` to a field the config really has)."""

    def test_every_built_in_kind_fits(self) -> None:
        for kind in known_kinds():
            check_config_class(get_config_class(kind))

    def test_outputs_without_reading_them_are_refused(self) -> None:
        class GivesOnly(WebhookConfig):
            def output_fields(self) -> list[str]:
                return ["x"]

        with self.assertRaises(ValueError):
            check_config_class(GivesOnly)

    def test_inputs_under_no_field_are_refused(self) -> None:
        class NoKey(BowerConfig):
            INPUT_MAP_FIELD: ClassVar[str] = "nope"

        with self.assertRaises(ValueError):
            check_config_class(NoKey)

    def test_a_kept_setting_the_kind_lacks_is_refused(self) -> None:
        # Misnamed, it would never be refused: older clients would drop it.
        class Misnamed(WebhookConfig):
            KEPT_WHEN_SAVED: ClassVar[Mapping[str, str]] = {"auht": "`auht: null`"}

        with self.assertRaises(ValueError):
            check_config_class(Misnamed)
