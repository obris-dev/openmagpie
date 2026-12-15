"""`include_fields`, the older way to write a Webhook or Log step's `fields`:
refused on input (rather than dropped, which would send the whole item), except
the `[]` a CLI from before `fields` sends on every save; and the migration
that folds the saved ones into `fields`."""

import importlib
from typing import Any, ClassVar
from unittest import mock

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

    def test_a_list_is_refused_with_how_to_write_it_now(self) -> None:
        resp = self._add(_old_webhook(["title", "url"]))
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertIn("include_fields is now fields", str(resp.json()))

    def test_any_other_shape_is_refused_not_a_server_error(self) -> None:
        for value in ([["title"]], [{"step": "01EXT", "field": "company"}], "", None, 0, "title"):
            self.assertEqual(self._add(_old_webhook(value)).status_code, 400, value)

    def test_an_older_clients_empty_list_is_the_item_as_it_is(self) -> None:
        # Such a CLI sends `[]` on every save; it meant the whole item.
        resp = self._add(_old_webhook([]))
        self.assertEqual(resp.status_code, 201, resp.content)
        self.assertEqual(resp.json()["action"]["config"]["fields"], {})
        self.assertNotIn("include_fields", self._saved(resp.json()["action"]["id"]))

    def test_an_older_clients_edit_of_a_step_with_a_map_is_told_to_upgrade(self) -> None:
        # A migrated step has its map; that CLI can't send one back, so its edit
        # would drop it: refused rather than widened to the whole item.
        step_id = self._add({"kind": "webhook", "config": {"url": URL, "fields": {"title": "title"}}}).json()["action"][
            "id"
        ]
        resp = self.client.put(f"/v1/actions/{step_id}", _old_webhook([]), format="json")
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertEqual(resp.json()["error"], "client_outdated")
        self.assertEqual(self._saved(step_id)["fields"], {"title": "title"})


class IncludeFieldsMigrationTests(_OneWatch):
    _MINIMAL: ClassVar[dict[str, dict[str, Any]]] = {
        "log": {},
        "webhook": {"url": URL},
        "bower": {"url": "https://bower.example.com/x", "columns": {"c_title": "title"}},
    }

    def _row(self, kind: str, config: dict[str, Any]) -> str:
        """A `kind` step whose stored config is `config`, as saved before this."""
        step = {"kind": kind, "config": self._MINIMAL[kind]}
        resp = self.client.post(f"/v1/watches/{self.watch_id}/actions", step, format="json")
        self.assertEqual(resp.status_code, 201, resp.content)
        row_id = resp.json()["action"]["id"]
        WatchAction.objects.filter(id=row_id).update(config=config)
        return row_id

    def _config(self, row_id: str) -> dict[str, Any]:
        return WatchAction.objects.get(id=row_id).config

    def test_folds_a_saved_list_into_the_map_and_drops_it(self) -> None:
        # The shape every saved step has: the list beside an empty map (both dumped).
        hook = self._row("webhook", {"url": URL, "include_fields": ["title", "url"], "fields": {}})
        log = self._row("log", {"prefix": "[w]", "include_fields": ["title"]})
        kept = self._row("log", {"prefix": "[w]", "include_fields": ["title"], "fields": {"who": "author"}})
        empty = self._row("log", {"prefix": "[w]", "include_fields": [], "fields": {}})
        null = self._row("log", {"prefix": "[w]", "include_fields": None})
        other = self._row(
            "bower", {"url": "https://bower.example.com/x", "columns": {"c": "t"}, "include_fields": ["t"]}
        )
        with mock.patch.object(_migration, "_BATCH", 2):  # across batches
            _migration.include_fields_into_fields(django_apps, None)
        self.assertEqual(self._config(hook), {"url": URL, "fields": {"title": "title", "url": "url"}})
        self.assertEqual(self._config(log), {"prefix": "[w]", "fields": {"title": "title"}})
        self.assertEqual(self._config(kept), {"prefix": "[w]", "fields": {"who": "author"}})
        self.assertEqual(self._config(empty), {"prefix": "[w]", "fields": {}})
        self.assertEqual(self._config(null), {"prefix": "[w]"})
        self.assertIn("include_fields", self._config(other))  # not a kind that had it: left alone
