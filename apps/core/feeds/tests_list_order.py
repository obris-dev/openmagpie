"""The feed detail's two time-ordered lists and their keyset cursors.

Items: newest published first (ingest time when there's no publish time), ties
by id. Sources: unpaged = every source in configured order (what export / set
rely on); paged = `?order=configured|recent`, recent being newest post first,
never-posted last. Every walk below pages with a small limit and checks each
row arrives exactly once, in order.
"""

from datetime import timedelta

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from auth_api.operations.signup import SignupOperation
from feeds.models import FeedItem, Source
from openmagpie_schema.feed import FeedItemListResponse, FeedView, SourceListResponse

NOW = timezone.now()


class ListOrderBase(TestCase):
    def setUp(self) -> None:
        self.user = SignupOperation(email="order@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        body = {
            "name": "f",
            "kind": "curated",
            "poll_interval_seconds": 300,
            "data": {"retention_days": 30},
            "sources": [{"spec": {"kind": "rss", "url": f"https://s{n}.test/rss", "name": f"s{n}"}} for n in range(5)],
        }
        response = self.client.post("/v1/feeds", body, format="json")
        self.assertEqual(response.status_code, 201, response.content)
        self.feed_id = response.json()["id"]
        self.account_id = Source.objects.filter(feed_id=self.feed_id).values_list("account_id", flat=True).first()

    def _walk(self, path: str, model, **params) -> list[str]:
        """Every id a paged list yields, following next_cursor to the end."""
        seen: list[str] = []
        after = None
        for _ in range(50):
            query = {**params, **({"after": after} if after else {})}
            response = self.client.get(path, query)
            self.assertEqual(response.status_code, 200, response.content)
            page = model.model_validate(response.json())
            seen.extend(row.id for row in page.items)
            if not page.next_cursor:
                return seen
            after = page.next_cursor
        self.fail("paging never ended")


class ItemOrderTests(ListOrderBase):
    def _item(self, external_id: str, occurred_at) -> str:
        item = FeedItem.objects.create(
            account_id=self.account_id,
            feed_id=self.feed_id,
            source_kind="rss",
            external_id=external_id,
            occurred_at=occurred_at,
            data={"title": external_id},
        )
        return str(item.id)

    def test_newest_published_first_not_ingest_order(self) -> None:
        old = self._item("old", NOW - timedelta(hours=12))
        new = self._item("new", NOW - timedelta(hours=1))
        middle = self._item("middle", NOW - timedelta(hours=5))

        page = FeedItemListResponse.model_validate(self.client.get(f"/v1/feeds/{self.feed_id}/items").json())

        self.assertEqual([i.id for i in page.items], [new, middle, old])

    def test_an_item_without_a_publish_time_sorts_by_when_it_was_ingested(self) -> None:
        older = self._item("older", NOW - timedelta(days=2))
        undated = self._item("undated", None)  # ingested now

        page = FeedItemListResponse.model_validate(self.client.get(f"/v1/feeds/{self.feed_id}/items").json())

        self.assertEqual([i.id for i in page.items], [undated, older])

    def test_paging_yields_every_item_once_across_tied_times(self) -> None:
        tied = NOW - timedelta(hours=3)
        ids = [self._item(f"tie{n}", tied) for n in range(4)] + [self._item("first", NOW), self._item("last", None)]

        walked = self._walk(f"/v1/feeds/{self.feed_id}/items", FeedItemListResponse, limit=2)

        self.assertEqual(sorted(walked), sorted(ids))
        self.assertEqual(len(walked), len(set(walked)))

    def test_a_bare_item_id_continues_from_that_item(self) -> None:
        first = self._item("a", NOW - timedelta(hours=1))
        second = self._item("b", NOW - timedelta(hours=2))
        third = self._item("c", NOW - timedelta(hours=3))

        response = self.client.get(f"/v1/feeds/{self.feed_id}/items", {"after": first})

        self.assertEqual([i.id for i in FeedItemListResponse.model_validate(response.json()).items], [second, third])

    def test_a_garbled_cursor_is_a_400(self) -> None:
        response = self.client.get(f"/v1/feeds/{self.feed_id}/items", {"after": "not a cursor!"})

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"], "invalid_cursor")


class SourceOrderTests(ListOrderBase):
    def _sources(self) -> list[Source]:
        return list(Source.objects.filter(feed_id=self.feed_id).order_by("id"))

    def test_without_limit_it_is_every_source_in_configured_order(self) -> None:
        # What `feed source export` -> `set` relies on: one page would replace
        # the whole set with that page.
        expected = [str(s.id) for s in self._sources()]

        page = SourceListResponse.model_validate(self.client.get(f"/v1/feeds/{self.feed_id}/sources").json())

        self.assertEqual([s.id for s in page.items], expected)
        self.assertIsNone(page.next_cursor)

    def test_configured_pages_walk_every_source_in_order(self) -> None:
        expected = [str(s.id) for s in self._sources()]

        walked = self._walk(f"/v1/feeds/{self.feed_id}/sources", SourceListResponse, limit=2)

        self.assertEqual(walked, expected)

    def test_recent_is_newest_post_first_and_never_posted_last(self) -> None:
        a, b, c, d, e = self._sources()
        Source.objects.filter(pk=a.pk).update(last_event_at=NOW - timedelta(days=3))
        Source.objects.filter(pk=b.pk).update(last_event_at=NOW - timedelta(hours=1))
        Source.objects.filter(pk=c.pk).update(last_event_at=NOW - timedelta(hours=1))  # tie with b
        # d and e never posted (creation seeds a watermark, so clear it)
        Source.objects.filter(pk__in=[d.pk, e.pk]).update(last_event_at=None)

        walked = self._walk(f"/v1/feeds/{self.feed_id}/sources", SourceListResponse, limit=2, order="recent")

        self.assertEqual(walked, [str(c.id), str(b.id), str(a.id), str(e.id), str(d.id)])

    def test_an_unknown_order_is_a_400(self) -> None:
        response = self.client.get(f"/v1/feeds/{self.feed_id}/sources", {"limit": 2, "order": "popular"})

        self.assertEqual(response.status_code, 400)

    def test_the_detail_can_leave_the_source_rows_out(self) -> None:
        full = FeedView.model_validate(self.client.get(f"/v1/feeds/{self.feed_id}").json())
        lean = FeedView.model_validate(self.client.get(f"/v1/feeds/{self.feed_id}", {"sources": "none"}).json())

        self.assertEqual(len(full.sources), 5)
        self.assertEqual(lean.sources, [])
        self.assertEqual(lean.source_count, 5)
