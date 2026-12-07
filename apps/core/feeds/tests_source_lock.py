"""Every change to a feed's source set is refused (409, nothing changed)
while another change holds the feed's source-set lock: removing some or all,
deleting one source, deleting the feed. (The edit's 409 is in
tests_feed_edit.py.)"""

from django.test import TestCase
from rest_framework.test import APIClient

from auth_api.operations.signup import SignupOperation
from common.locks import feed_set_lock
from feeds.models import Feed, Source


class SourceLockRefusalTests(TestCase):
    def setUp(self) -> None:
        user = SignupOperation(email="lock@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=user)
        body = {
            "name": "Locked",
            "poll_interval_seconds": 300,
            "data": {"retention_days": 30},
            "sources": [{"spec": {"kind": "reddit_subreddit", "subreddit": "selfhosted"}}],
        }
        response = self.client.post("/v1/feeds", body, format="json")
        self.assertEqual(response.status_code, 201, response.content)
        self.feed_id = response.json()["id"]
        self.source_id = str(Source.objects.get(feed_id=self.feed_id).id)

    def _while_locked(self, method: str, url: str, body: dict | None = None):
        with feed_set_lock(self.feed_id) as held:
            self.assertTrue(held)
            return getattr(self.client, method)(url, body, format="json")

    def _unchanged(self) -> None:
        self.assertTrue(Feed.objects.filter(id=self.feed_id).exists())
        self.assertTrue(Source.objects.filter(id=self.source_id).exists())

    def test_removing_sources_is_refused(self) -> None:
        url = f"/v1/feeds/{self.feed_id}/sources"
        for body in ({"ids": [self.source_id]}, {"all": True}):
            with self.subTest(body=body):
                response = self._while_locked("delete", url, body)
                self.assertEqual(response.status_code, 409, response.content)
                self.assertIn("in progress", response.json()["detail"])
        self._unchanged()

    def test_deleting_one_source_is_refused(self) -> None:
        response = self._while_locked("delete", f"/v1/feed-sources/{self.source_id}")

        self.assertEqual(response.status_code, 409, response.content)
        self._unchanged()

    def test_deleting_the_feed_is_refused(self) -> None:
        response = self._while_locked("delete", f"/v1/feeds/{self.feed_id}")

        self.assertEqual(response.status_code, 409, response.content)
        self._unchanged()
