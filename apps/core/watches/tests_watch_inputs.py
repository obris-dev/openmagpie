"""`GET /v1/watches/<id>/fields?kind=`: what a step of a kind added to the
watch could take, before it exists, so a form adding one has its choices."""

from typing import Any

import ulid
from django.test import TestCase
from rest_framework.test import APIClient

from auth_api.operations.signup import SignupOperation
from feeds.models import Feed, Source
from openmagpie_schema.watch import ItemFieldOption
from openmagpie_schema.watch_enums import BowerColumnType
from watches.models import Watch, WatchFeed
from watches.services.item_fields import WatchItemFieldsService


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
        return (client or self.client).get(f"/v1/watches/{self.watch_id}/fields{query}")

    def test_lists_every_step_with_outputs_none_left_out(self) -> None:
        resp = self._inputs("log")
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(
            resp.json(),
            {
                "item": [],  # no feeds yet: no item fields
                "steps": [
                    {
                        "step": self.ids[0],
                        "rank": 0,
                        "kind": "extract",
                        "fields": ["company", "role"],
                        "outputs": [
                            {"field": "company", "label": "Company", "column_type": None},
                            {"field": "role", "label": "Role", "column_type": None},
                        ],
                        "runs_after": False,
                    },
                    {
                        "step": self.ids[2],
                        "rank": 2,
                        "kind": "extract",
                        "fields": ["pay"],
                        "outputs": [{"field": "pay", "label": "Pay", "column_type": None}],
                        # Added last, nothing runs after it.
                        "runs_after": False,
                    },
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
        bower_types = {option["field"]: option["column_type"] for option in self._inputs("bower").json()["item"]}
        self.assertIn("categories", log_fields)
        self.assertNotIn("categories", bower_types)
        # An OpenBower step's fields carry the column type a new signal gives them; a log's none.
        self.assertEqual((bower_types["title"], bower_types["url"]), ("text", "url"))
        self.assertIsNone(self._inputs("log").json()["item"][0]["column_type"])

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

    def test_each_output_has_its_label_and_type_and_the_steps_after_are_marked(self) -> None:
        # The chain: Extract (company, role), a webhook, Extract (pay).
        steps = self._inputs("bower").json()["steps"]
        self.assertEqual(
            steps[0]["outputs"],
            [
                {"field": "company", "label": "Company", "column_type": "text"},
                {"field": "role", "label": "Role", "column_type": "text"},
            ],
        )
        # Added last, nothing runs after it; a log's outputs carry no column type.
        self.assertEqual([step["runs_after"] for step in steps], [False, False])
        self.assertIsNone(self._inputs("log").json()["steps"][0]["outputs"][0]["column_type"])
        # FAILS (a client working out what runs after) if the server doesn't say.
        placed = self.client.get(f"/v1/watches/{self.watch_id}/fields?kind=bower&rank=1").json()["steps"]
        self.assertEqual([(step["rank"], step["runs_after"]) for step in placed], [(0, False), (2, True)])
        own = self.client.get(f"/v1/actions/{self.ids[1]}/fields").json()["steps"]
        self.assertEqual([(step["rank"], step["runs_after"]) for step in own], [(0, False), (2, True)])
        # Under `rank`, never a 500: "²" passes str.isdigit but not int(), and a rank is never negative.
        for bad in ("x", "²", "-1", "9" * 5000):
            refused = self.client.get(f"/v1/watches/{self.watch_id}/fields?kind=bower&rank={bad}")
            self.assertEqual((refused.status_code, list(refused.json())), (400, ["rank"]), bad)
        # Its older path answers the same, for a page loaded before the rename.
        older = self.client.get(f"/v1/watches/{self.watch_id}/inputs?kind=bower&rank=1").json()
        self.assertEqual(older, self.client.get(f"/v1/watches/{self.watch_id}/fields?kind=bower&rank=1").json())

    def test_a_column_type_a_newer_server_adds_still_reads(self) -> None:
        option = ItemFieldOption.model_validate({"field": "x", "label": "X", "column_type": "spreadsheet"})
        self.assertEqual(option.column_type, "spreadsheet")
        self.assertEqual(
            ItemFieldOption.model_validate({"field": "x", "label": "X", "column_type": "url"}).column_type,
            BowerColumnType.URL,
        )

    def test_the_kinds_are_read_in_three_queries_however_many_feeds_and_sources(self) -> None:
        watch = Watch.objects.get(id=self.watch_id)
        account_id = str(watch.account_id)

        def subscribe(*kinds: str) -> None:
            feed = Feed.objects.create(account_id=account_id, user_id=str(self.user.id), name="f", kind="curated")
            WatchFeed.objects.create(account_id=account_id, watch_id=self.watch_id, feed_id=str(feed.id))
            for n, kind in enumerate(kinds):
                spec = (
                    {"kind": kind, "url": f"https://blog{n}.example.com/rss"}
                    if kind == "rss"
                    else {"kind": kind, "subreddit": f"s{n}"}
                )
                Source.objects.create(
                    id=ulid.ulid(),
                    account_id=account_id,
                    feed_id=str(feed.id),
                    kind=kind,
                    spec=spec,
                    spec_hash=f"{feed.id}{n}",
                )

        subscribe("reddit_subreddit", "reddit_subreddit", "rss")
        subscribe("rss", "rss")
        service = WatchItemFieldsService(account_id=account_id)
        # FAILS (a query per feed, every source read) if the kinds are read feed by feed.
        with self.assertNumQueries(3):
            kinds = service.source_kinds(watch)
        # Each kind once (their order is the feeds' and then the sources' ids).
        self.assertEqual(sorted(kinds), ["reddit_subreddit", "rss"])
        for _ in range(5):
            subscribe("rss", "reddit_subreddit", "rss")
        with self.assertNumQueries(3):
            self.assertEqual(sorted(service.source_kinds(watch)), ["reddit_subreddit", "rss"])
