"""A delivery's map may name another step's value (`{"step": <id>, "field":
<name>}`): every save checks it names a step of the watch that offers that
field, wherever it sits (no ordering rule), and a step another one maps from
can't be removed or lose that field. The checks read the chain in Python,
never the stored configs by query."""

from typing import Any

from django.test import TestCase
from rest_framework.test import APIClient

from auth_api.operations.signup import SignupOperation
from watches.models import Watch, WatchAction

URL = "https://h.example.com/x"


def _extract(*names: str) -> dict[str, Any]:
    return {"kind": "extract", "config": {"fields": [{"name": n, "description": f"the {n}"} for n in names]}}


def _webhook(fields: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"kind": "webhook", "config": {"url": URL, "fields": fields or {}}}


class StepValueCheckTests(TestCase):
    def setUp(self) -> None:
        self.user = SignupOperation(email="stepvalues@example.com", password="Str0ng-Passw0rd!").run()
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

    def test_a_delivery_maps_a_field_another_step_offers(self) -> None:
        resp = self._add(_webhook({"title": "title", "who": self._ref("company")}))
        self.assertEqual(resp.status_code, 201, resp.content)
        self.assertEqual(resp.json()["action"]["config"]["fields"]["who"], self._ref("company"))

    def test_refuses_a_field_the_step_does_not_offer_under_its_key(self) -> None:
        resp = self._add(_webhook({"pay": self._ref("salary")}))
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertEqual(resp.json(), {"config": {"fields.pay": ["Step 1 (extract) has no field 'salary'"]}})

    def test_refuses_a_step_not_in_the_watch(self) -> None:
        resp = self._add(_webhook({"who": self._ref("company", step="01J00000000000000000000000")}))
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertIn("fields.who", resp.json()["config"])

    def test_refuses_a_bower_column_the_same_way(self) -> None:
        resp = self._add({"kind": "bower", "config": {"url": URL, "columns": {"c_pay": self._ref("salary")}}})
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertIn("columns.c_pay", resp.json()["config"])

    def test_a_dry_run_add_is_checked_too(self) -> None:
        resp = self.client.post(
            f"/v1/watches/{self.watch_id}/actions?dry_run=true", _webhook({"pay": self._ref("x")}), format="json"
        )
        self.assertEqual(resp.status_code, 400, resp.content)

    def test_a_step_mapped_from_cannot_be_removed_until_nothing_maps_it(self) -> None:
        webhook_id = self._add(_webhook({"who": self._ref("company")})).json()["action"]["id"]
        resp = self.client.delete(f"/v1/actions/{self.extract_id}")
        self.assertEqual(resp.status_code, 409, resp.content)
        self.assertEqual(resp.json()["detail"], "Step 2 (webhook) sends values from this step; change it first")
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

    def test_an_edit_cannot_drop_a_field_another_step_maps(self) -> None:
        self._add(_webhook({"who": self._ref("company")}))
        resp = self.client.put(f"/v1/actions/{self.extract_id}", _extract("role"), format="json")
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertEqual(resp.json(), {"config": ["Step 2 (webhook) sends a field this edit removes; change it first"]})
        # Keeping the mapped field is fine.
        resp = self.client.put(f"/v1/actions/{self.extract_id}", _extract("company", "pay"), format="json")
        self.assertEqual(resp.status_code, 200, resp.content)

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


class StepValuesEndpointTests(TestCase):
    def setUp(self) -> None:
        self.user = SignupOperation(email="stepvaluesapi@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        actions = [_extract("company", "role"), _webhook(), _extract("pay")]
        resp = self.client.post("/v1/watches", {"name": "w", "feed_ids": [], "actions": actions}, format="json")
        self.assertEqual(resp.status_code, 201, resp.content)
        self.ids = [action["id"] for action in resp.json()["actions"]]

    def test_lists_every_other_step_with_values_wherever_it_sits(self) -> None:
        resp = self.client.get(f"/v1/actions/{self.ids[1]}/values")
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(
            resp.json(),
            {
                "post": [],  # no feeds yet: no post fields
                "steps": [
                    {"step": self.ids[0], "rank": 0, "kind": "extract", "fields": ["company", "role"]},
                    {"step": self.ids[2], "rank": 2, "kind": "extract", "fields": ["pay"]},
                ],
            },
        )

    def test_another_accounts_step_is_not_found(self) -> None:
        other = SignupOperation(email="stepvaluesother@example.com", password="Str0ng-Passw0rd!").run()
        client = APIClient()
        client.force_authenticate(user=other)
        self.assertEqual(client.get(f"/v1/actions/{self.ids[1]}/values").status_code, 404)
