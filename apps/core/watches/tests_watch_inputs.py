"""`GET /v1/watches/<id>/inputs?kind=`: what a step of a kind added to the
watch could take, before it exists, so a form adding one has its choices."""

from typing import Any

import ulid
from django.test import TestCase
from rest_framework.test import APIClient

from auth_api.operations.signup import SignupOperation
from feeds.models import Feed, Source
from watches.models import Watch


def _extract(*names: str) -> dict[str, Any]:
    return {"kind": "extract", "config": {"fields": [{"name": n, "description": f"the {n}"} for n in names]}}


class WatchInputsTests(TestCase):
    def setUp(self) -> None:
        self.user = SignupOperation(email="watchinputs@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        webhook = {"kind": "webhook", "config": {"url": "https://h.example.com/x", "fields": {}}}
        actions = [_extract("company", "role"), webhook, _extract("pay")]
        resp = self.client.post("/v1/watches", {"name": "w", "feed_ids": [], "actions": actions}, format="json")
        self.assertEqual(resp.status_code, 201, resp.content)
        self.watch_id = resp.json()["id"]
        self.ids = [action["id"] for action in resp.json()["actions"]]

    def _inputs(self, kind: str | None, client: APIClient | None = None):
        query = f"?kind={kind}" if kind is not None else ""
        return (client or self.client).get(f"/v1/watches/{self.watch_id}/inputs{query}")

    def test_lists_every_step_with_outputs_none_left_out(self) -> None:
        resp = self._inputs("log")
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(
            resp.json(),
            {
                "item": [],  # no feeds yet: no item fields
                "steps": [
                    {"step": self.ids[0], "rank": 0, "kind": "extract", "fields": ["company", "role"]},
                    {"step": self.ids[2], "rank": 2, "kind": "extract", "fields": ["pay"]},
                ],
            },
        )

    def test_the_kind_narrows_the_item_fields_as_it_would_for_a_saved_step(self) -> None:
        # An RSS item carries `categories` (a list): a log can take it, an OpenBower cell can't.
        account_id = str(Watch.objects.get(id=self.watch_id).account_id)
        feed = Feed.objects.create(account_id=account_id, user_id=str(self.user.id), name="f", kind="curated")
        Source.objects.create(
            id=ulid.ulid(),
            account_id=account_id,
            feed_id=str(feed.id),
            kind="rss",
            spec={"kind": "rss", "url": "https://blog.example.com/rss"},
            spec_hash="h1",
        )
        resp = self.client.patch(f"/v1/watches/{self.watch_id}", {"feed_ids": [str(feed.id)]}, format="json")
        self.assertEqual(resp.status_code, 200, resp.content)
        log_fields = [option["field"] for option in self._inputs("log").json()["item"]]
        bower_fields = [option["field"] for option in self._inputs("bower").json()["item"]]
        self.assertIn("categories", log_fields)
        self.assertNotIn("categories", bower_fields)
        self.assertIn("title", bower_fields)

    def test_an_unknown_or_missing_kind_is_refused(self) -> None:
        for kind in ("nope", None):
            resp = self._inputs(kind)
            self.assertEqual(resp.status_code, 400, kind)
            self.assertIn("kind", resp.json())

    def test_another_accounts_watch_is_not_found(self) -> None:
        other = SignupOperation(email="watchinputsother@example.com", password="Str0ng-Passw0rd!").run()
        client = APIClient()
        client.force_authenticate(user=other)
        resp = self._inputs("log", client)
        self.assertEqual(resp.status_code, 404)
        self.assertNotIn("item", resp.json())  # nothing of the watch's fields leaks
