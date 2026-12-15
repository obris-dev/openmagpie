"""`include_fields`, the older way to write a Webhook or Log step's `fields`:
still taken on input (an older CLI sends it), folded into `fields`, never
stored or returned; and the migration that folds the saved ones."""

import importlib
from typing import Any

from django.apps import apps as django_apps
from django.test import TestCase
from rest_framework.test import APIClient

from auth_api.operations.signup import SignupOperation
from watches.models import WatchAction

URL = "https://h.example.com/x"
_migration = importlib.import_module("watches.migrations.0017_include_fields_into_fields")


def _old_webhook(include_fields: Any, **config: Any) -> dict[str, Any]:
    """A webhook step as a CLI from before `fields` sends it."""
    return {"kind": "webhook", "config": {"url": URL, "include_fields": include_fields, **config}}


class _OneWatch(TestCase):
    """A signed-in user with one empty watch (no tests of its own)."""

    def setUp(self) -> None:
        self.user = SignupOperation(email="includefields@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        resp = self.client.post("/v1/watches", {"name": "w", "feed_ids": [], "actions": []}, format="json")
        self.assertEqual(resp.status_code, 201, resp.content)
        self.watch_id = resp.json()["id"]


class IncludeFieldsTests(_OneWatch):
    def _add(self, step: dict[str, Any]):
        return self.client.post(f"/v1/watches/{self.watch_id}/actions", step, format="json")

    def _saved(self, step_id: str) -> dict[str, Any]:
        return WatchAction.objects.get(id=step_id).config

    def test_an_older_clients_list_is_saved_as_the_map_it_meant(self) -> None:
        resp = self._add(_old_webhook(["title", "url"]))
        self.assertEqual(resp.status_code, 201, resp.content)
        self.assertEqual(resp.json()["action"]["config"]["fields"], {"title": "title", "url": "url"})
        saved = self._saved(resp.json()["action"]["id"])
        self.assertEqual(saved["fields"], {"title": "title", "url": "url"})
        self.assertNotIn("include_fields", saved)

    def test_an_edit_with_the_list_is_saved_as_the_map(self) -> None:
        step_id = self._add({"kind": "log", "config": {"fields": {}}}).json()["action"]["id"]
        resp = self.client.put(
            f"/v1/actions/{step_id}", {"kind": "log", "config": {"include_fields": ["title"]}}, format="json"
        )
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(self._saved(step_id)["fields"], {"title": "title"})

    def test_an_empty_list_is_the_item_as_it_is(self) -> None:
        resp = self._add(_old_webhook([]))
        self.assertEqual(resp.json()["action"]["config"]["fields"], {})

    def test_both_set_is_refused(self) -> None:
        resp = self._add(_old_webhook(["title"], fields={"who": "author"}))
        self.assertEqual(resp.status_code, 400, resp.content)

    def test_its_names_take_the_maps_checks(self) -> None:
        for names in (["tit\u0000le"], [""], ["x" * 65], "title"):
            self.assertEqual(self._add(_old_webhook(names)).status_code, 400, names)

    def test_its_names_take_the_maps_bound(self) -> None:
        names = [f"f{i}" for i in range(129)]
        self.assertEqual(self._add(_old_webhook(names)).status_code, 400)
        self.assertEqual(self._add(_old_webhook(names[:128])).status_code, 201)


class IncludeFieldsMigrationTests(_OneWatch):
    def _row(self, config: dict[str, Any]) -> WatchAction:
        """A log step whose config is `config`, as saved before `fields`."""
        resp = self.client.post(f"/v1/watches/{self.watch_id}/actions", {"kind": "log", "config": {}}, format="json")
        row_id = resp.json()["action"]["id"]
        WatchAction.objects.filter(id=row_id).update(config=config)
        return WatchAction.objects.get(id=row_id)

    def test_folds_a_saved_list_into_the_map_and_drops_it(self) -> None:
        hook = self._row({"prefix": "[w]", "include_fields": ["title", "url"]})
        kept = self._row({"prefix": "[w]", "include_fields": ["title"], "fields": {"who": "author"}})
        empty = self._row({"prefix": "[w]", "include_fields": []})
        _migration.include_fields_into_fields(django_apps, None)
        self.assertEqual(
            WatchAction.objects.get(id=hook.id).config, {"prefix": "[w]", "fields": {"title": "title", "url": "url"}}
        )
        self.assertEqual(WatchAction.objects.get(id=kept.id).config, {"prefix": "[w]", "fields": {"who": "author"}})
        self.assertEqual(WatchAction.objects.get(id=empty.id).config, {"prefix": "[w]"})
