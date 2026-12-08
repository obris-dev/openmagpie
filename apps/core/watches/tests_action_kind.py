"""A step's kind is fixed once it exists: an edit (the whole watch's PUT, or
one action's PUT) that changes it is refused, so a step's run history is
always of one kind. Same-kind edits and reorders still go through."""

from django.test import TestCase
from rest_framework.test import APIClient

from auth_api.operations.signup import SignupOperation
from watches.models import WatchAction

LOG = {"kind": "log", "config": {"prefix": "[k]"}}
FILTER = {"kind": "semantic_filter", "config": {"instructions": "coach hires", "threshold": 0.8}}


class ActionKindIsFixedTests(TestCase):
    def setUp(self) -> None:
        self.user = SignupOperation(email="actionkind@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        resp = self.client.post("/v1/watches", {"name": "w", "feed_ids": [], "actions": [FILTER, LOG]}, format="json")
        self.assertEqual(resp.status_code, 201, resp.content)
        self.watch = resp.json()
        self.filter_id, self.log_id = (a["id"] for a in self.watch["actions"])

    def _put_watch(self, actions: list[dict]):
        body = {"name": "w", "feed_ids": [], "is_active": True, "actions": actions}
        return self.client.put(f"/v1/watches/{self.watch['id']}", body, format="json")

    def _assert_kind_refused(self, resp) -> None:
        self.assertEqual(resp.status_code, 409, resp.content)
        self.assertEqual(resp.json()["error"], "kind_immutable")
        self.assertIn("kind cannot be changed", resp.json()["detail"])

    def test_a_watch_edit_that_changes_a_kind_saves_nothing(self) -> None:
        # The same edit also renames and pauses the watch: none of it may land.
        actions = [{**FILTER, "id": self.filter_id}, {**FILTER, "id": self.log_id}]
        body = {"name": "renamed", "feed_ids": [], "is_active": False, "actions": actions}
        for suffix in ("?dry_run=true", ""):
            with self.subTest(suffix=suffix):
                self._assert_kind_refused(
                    self.client.put(f"/v1/watches/{self.watch['id']}{suffix}", body, format="json")
                )
        watch = self.client.get(f"/v1/watches/{self.watch['id']}").json()
        self.assertEqual((watch["name"], watch["is_active"]), ("w", True))
        self.assertEqual(WatchAction.objects.get(id=self.log_id).kind, "log")

    def test_an_action_edit_cannot_change_its_kind(self) -> None:
        # A log step sent as a filter with the log's own config: the kind refusal
        # comes first, not a "missing instructions" error for the new kind.
        sent_as_filter = {"kind": "semantic_filter", "config": {"prefix": "[k]"}}
        for body in (FILTER, sent_as_filter):
            for suffix in ("", "?dry_run=true"):
                with self.subTest(body=body["config"], suffix=suffix):
                    self._assert_kind_refused(
                        self.client.put(f"/v1/actions/{self.log_id}{suffix}", body, format="json")
                    )
        self.assertEqual(WatchAction.objects.get(id=self.log_id).kind, "log")

    def test_same_kind_edits_and_reorders_still_apply(self) -> None:
        edited = {**LOG, "id": self.log_id, "config": {"prefix": "[edited]"}}
        resp = self._put_watch([edited, {**FILTER, "id": self.filter_id}])
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual([a["id"] for a in resp.json()["actions"]], [self.log_id, self.filter_id])
        self.assertEqual(WatchAction.objects.get(id=self.log_id).config["prefix"], "[edited]")

    def test_replacing_a_step_is_remove_plus_add(self) -> None:
        resp = self._put_watch([{**FILTER, "id": self.filter_id}, FILTER])  # drop the log, add a new filter
        self.assertEqual(resp.status_code, 200, resp.content)
        ids = [a["id"] for a in resp.json()["actions"]]
        self.assertEqual(ids[0], self.filter_id)
        self.assertNotEqual(ids[1], self.log_id)
        self.assertFalse(WatchAction.objects.filter(id=self.log_id).exists())
