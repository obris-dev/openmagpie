"""A watch saved with a feed that was deleted after the request was checked
(the gap `FeedService.lock` closes; the two-connection race itself is in
feeds/tests_feed_delete_race.py): the save fails whole, as `FeedsGoneError`
in the service and a 400 keyed `feed_ids` over HTTP."""

from unittest import mock

from django.test import TestCase
from rest_framework.test import APIClient

from accounts.services import AccountService
from auth_api.operations.signup import SignupOperation
from feeds.services import FeedService
from watches.models import Watch, WatchFeed
from watches.services import WatchService
from watches.services.watches._service import FeedsGoneError

GONE = "01GONE0000000000000000000A"
LOG = [{"kind": "log", "config": {"prefix": "[A]"}}]


class FeedsGoneTests(TestCase):
    def setUp(self) -> None:
        self.user = SignupOperation(email="gone@example.com", password="Str0ng-Passw0rd!").run()
        account_id = AccountService.Global.primary_account_id_for(user_id=str(self.user.id))
        assert account_id is not None  # signup always binds a primary account
        self.account_id = account_id
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.feed_id = str(
            FeedService(account_id=account_id)
            .create(
                user_id=str(self.user.id),
                name="Kept",
                kind="curated",
                poll_interval_seconds=300,
                data={"retention_days": 30},
            )
            .id
        )

    def test_an_edit_adding_a_gone_feed_saves_nothing(self) -> None:
        svc = WatchService(account_id=self.account_id)
        watch = svc.create(user_id=str(self.user.id), name="Before", feed_ids=[self.feed_id], actions=[])

        with self.assertRaises(FeedsGoneError) as raised:
            svc.update(watch, name="After", is_active=True, feed_ids=[self.feed_id, GONE], actions=[])

        self.assertEqual(raised.exception.feed_ids, [GONE])
        self.assertEqual(Watch.objects.get(id=watch.id).name, "Before")
        self.assertEqual(
            list(WatchFeed.objects.filter(watch_id=watch.id).values_list("feed_id", flat=True)), [self.feed_id]
        )

    def test_over_http_it_is_a_400_on_feed_ids(self) -> None:
        # The request's check sees every feed; the save's lock finds GONE gone,
        # as when it is deleted in between.
        def every_feed_exists(svc, ids):
            return set(ids)

        created = self.client.post("/v1/watches", {"name": "w", "feed_ids": [], "actions": LOG}, format="json")
        self.assertEqual(created.status_code, 201, created.content)
        watch_url = f"/v1/watches/{created.json()['id']}"
        body = {"name": "w", "feed_ids": [self.feed_id, GONE], "actions": LOG}

        with mock.patch.object(FeedService, "existing_ids", every_feed_exists):
            on_create = self.client.post("/v1/watches", body, format="json")
            on_edit = self.client.put(watch_url, body, format="json")

        for response in (on_create, on_edit):
            self.assertEqual(response.status_code, 400, response.content)
            self.assertIn(GONE, response.json()["feed_ids"][0])
        self.assertEqual(Watch.objects.count(), 1)
        self.assertFalse(WatchFeed.objects.filter(feed_id=GONE).exists())
