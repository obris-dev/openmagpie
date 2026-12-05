"""The feed detail's two lists and their cursors.

Items: newest published first (`occurred_at`), ties by id, paged by an opaque
(time, id) cursor. Sources: configured order; unpaged = every source (what
export / set rely on), `?limit=` pages by id. Every walk below pages with a
small limit and checks each row arrives exactly once, in order.
"""

import base64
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

    def test_paging_yields_every_item_once_in_order_across_tied_times(self) -> None:
        tied = NOW - timedelta(hours=3)
        ids = [self._item(f"tie{n}", tied) for n in range(4)] + [
            self._item("first", NOW),
            self._item("last", NOW - timedelta(days=1)),
        ]

        walked = self._walk(f"/v1/feeds/{self.feed_id}/items", FeedItemListResponse, limit=2)

        self.assertEqual(sorted(walked), sorted(ids))
        self.assertEqual(len(walked), len(set(walked)))
        times = list(FeedItem.objects.filter(id__in=walked).values_list("id", "occurred_at"))
        by_id = dict(times)
        self.assertEqual([by_id[i] for i in walked], sorted(by_id.values(), reverse=True))

    def test_a_page_that_ends_the_list_has_no_cursor(self) -> None:
        # Exactly `limit` items left: the page carries them all and no cursor,
        # so a client never asks for an empty page.
        self._item("a", NOW)
        self._item("b", NOW - timedelta(hours=1))

        page = FeedItemListResponse.model_validate(
            self.client.get(f"/v1/feeds/{self.feed_id}/items", {"limit": 2}).json()
        )

        self.assertEqual(len(page.items), 2)
        self.assertIsNone(page.next_cursor)

    def test_a_bare_item_id_is_not_a_cursor(self) -> None:
        # `after` takes the opaque next_cursor; an item id (the old contract) is a 400.
        item = self._item("a", NOW)

        response = self.client.get(f"/v1/feeds/{self.feed_id}/items", {"after": item})

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"], "invalid_cursor")

    def test_a_cursor_without_a_timezone_is_a_400(self) -> None:
        naive = base64.urlsafe_b64encode(b"2026-12-05T10:00:00|01ABC").decode()

        response = self.client.get(f"/v1/feeds/{self.feed_id}/items", {"after": naive})

        self.assertEqual(response.status_code, 400)

    def test_a_garbled_cursor_is_a_400(self) -> None:
        response = self.client.get(f"/v1/feeds/{self.feed_id}/items", {"after": "not a cursor!"})

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"], "invalid_cursor")


class SourcePagingTests(ListOrderBase):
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

    def test_a_source_page_that_ends_the_list_has_no_cursor(self) -> None:
        page = SourceListResponse.model_validate(
            self.client.get(f"/v1/feeds/{self.feed_id}/sources", {"limit": 5}).json()
        )

        self.assertEqual(len(page.items), 5)
        self.assertIsNone(page.next_cursor)

    def test_the_detail_can_leave_the_source_rows_out(self) -> None:
        full = FeedView.model_validate(self.client.get(f"/v1/feeds/{self.feed_id}").json())
        lean = FeedView.model_validate(self.client.get(f"/v1/feeds/{self.feed_id}", {"sources": "none"}).json())

        self.assertEqual(len(full.sources), 5)
        self.assertEqual(lean.sources, [])
        self.assertEqual(lean.source_count, 5)

    def test_pause_answers_lean_when_asked(self) -> None:
        url = f"/v1/feeds/{self.feed_id}"
        lean = self.client.patch(f"{url}?sources=none", {"is_active": False}, format="json")
        full = self.client.patch(url, {"is_active": True}, format="json")

        self.assertEqual(lean.status_code, 200, lean.content)
        lean_view = FeedView.model_validate(lean.json())
        self.assertFalse(lean_view.is_active)
        self.assertEqual((lean_view.sources, lean_view.source_count), ([], 5))
        self.assertEqual(len(FeedView.model_validate(full.json()).sources), 5)
