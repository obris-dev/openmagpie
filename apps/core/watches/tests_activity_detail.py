"""`GET /v1/action-activity/<id>`: one run in full, for a run's drawer and the
CLI's `magpie activity get`."""

import ulid
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from auth_api.operations.signup import SignupOperation
from feeds.models import Feed, FeedItem
from watches.models import WatchAction, WatchActionRun


class ActionActivityDetailTests(TestCase):
    """`GET /v1/action-activity/<id>`: one run in full, with the joined item /
    feed / action; a pruned item leaves those joins null; unknown id is 404."""

    def setUp(self) -> None:
        self.user = SignupOperation(email="actdetail@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        resp = self.client.post(
            "/v1/watches",
            {
                "name": "w",
                "feed_ids": [],
                "actions": [{"kind": "semantic_filter", "config": {"instructions": "coach hires", "threshold": 0.8}}],
            },
            format="json",
        )
        self.action_id = resp.json()["actions"][0]["id"]
        self.account_id = WatchAction.objects.get(id=self.action_id).account_id

    def _run(self, feed_item_id: str) -> WatchActionRun:
        return WatchActionRun.objects.create(
            account_id=self.account_id,
            watch_id=ulid.ulid(),
            action_id=self.action_id,
            kind="semantic_filter",  # the run self-describes its kind so the wire types its result
            feed_item_id=feed_item_id,
            state="succeeded",
            scheduled_at=timezone.now(),
            completed_at=timezone.now(),
            result={"passed": True, "score": 0.9, "reason": "matched"},
        )

    def test_detail_joins_run_item_feed_action(self) -> None:
        feed = Feed.objects.create(account_id=self.account_id, user_id=ulid.ulid(), kind="rss", name="Athletics")
        item = FeedItem.objects.create(
            account_id=self.account_id,
            feed_id=feed.id,
            source_kind="rss",
            external_id="ext-1",
            source_label="Example U",
            occurred_at=timezone.now(),
            data={"title": "Coach hired", "url": "https://x.test/a"},
        )
        run = self._run(str(item.id))
        resp = self.client.get(f"/v1/action-activity/{run.id}")
        self.assertEqual(resp.status_code, 200, resp.content)
        body = resp.json()
        self.assertEqual(body["run"]["id"], str(run.id))
        self.assertEqual(body["run"]["result"]["score"], 0.9)
        self.assertEqual(body["feed_item"]["title"], "Coach hired")
        self.assertEqual(body["feed_item"]["feed_id"], str(feed.id))
        self.assertEqual(body["feed"]["name"], "Athletics")
        self.assertEqual(body["action"]["kind"], "semantic_filter")

    def test_pruned_item_leaves_joins_null(self) -> None:
        pruned_id = ulid.ulid()
        run = self._run(pruned_id)  # no such item
        body = self.client.get(f"/v1/action-activity/{run.id}").json()
        self.assertIsNone(body["feed_item"])
        self.assertIsNone(body["feed"])
        self.assertEqual(body["run"]["feed_item_id"], pruned_id)

    def test_unknown_activity_is_404(self) -> None:
        self.assertEqual(self.client.get(f"/v1/action-activity/{ulid.ulid()}").status_code, 404)

    def test_detail_carries_attempts_and_the_posts_excerpt(self) -> None:
        feed = Feed.objects.create(account_id=self.account_id, user_id=ulid.ulid(), kind="rss", name="Athletics")

        def item(content: str) -> FeedItem:
            return FeedItem.objects.create(
                account_id=self.account_id,
                feed_id=feed.id,
                source_kind="rss",
                external_id=ulid.ulid(),
                occurred_at=timezone.now(),
                data={"title": "t", "content": content},
            )

        short = self._run(str(item("  We hired a\n\nnew coach.  ").id))
        WatchActionRun.objects.filter(id=short.id).update(attempts=2)
        body = self.client.get(f"/v1/action-activity/{short.id}").json()
        self.assertEqual((body["attempts"], body["excerpt"]), (2, "We hired a new coach."))

        long = self._run(str(item("word " * 200).id))
        excerpt = self.client.get(f"/v1/action-activity/{long.id}").json()["excerpt"]
        self.assertTrue(excerpt.endswith("word…") and len(excerpt) <= 401, excerpt)

        bare = self._run(str(item("").id))  # a bare link has no text of its own
        self.assertEqual(self.client.get(f"/v1/action-activity/{bare.id}").json()["excerpt"], "")
        pruned = self._run(ulid.ulid())
        self.assertEqual(self.client.get(f"/v1/action-activity/{pruned.id}").json()["excerpt"], "")
