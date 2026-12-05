"""`FeedApi.list_sources` reads the whole source list, a page at a time.

`feed source export` -> `set` replaces a feed's sources with what export read,
so the read must follow every page: stopping at one would drop the rest.

Stdlib `unittest`, like the rest of the CLI tests. Run with:
  uv run --package openmagpie python -m unittest discover -s apps/cli/tests
"""

from __future__ import annotations

import unittest
from typing import Any, cast

from openmagpie.api.feed import SOURCES_PAGE_SIZE, FeedApi
from openmagpie.http import MagpieClient


def _source(n: int) -> dict[str, Any]:
    return {"id": f"src{n:03d}", "spec": {"kind": "rss", "url": f"https://s{n}.test/rss"}, "display": f"s{n}"}


class _PagedServer:
    """Answers GET .../sources in pages of `page_size`, like the API with ?limit=."""

    def __init__(self, total: int, page_size: int) -> None:
        self.rows = [_source(n) for n in range(total)]
        self.page_size = page_size
        self.calls: list[dict[str, Any]] = []

    def get(self, path: str, *, params: dict[str, Any] | None = None, **_: Any) -> dict[str, Any]:
        params = params or {}
        self.calls.append(params)
        after = params.get("after")
        start = 0 if after is None else next(i for i, r in enumerate(self.rows) if r["id"] == after) + 1
        page = self.rows[start : start + self.page_size]
        more = start + self.page_size < len(self.rows)
        return {"items": page, "next_cursor": page[-1]["id"] if more and page else None}


class ListSourcesPagingTests(unittest.TestCase):
    def test_follows_every_page_to_the_whole_list(self) -> None:
        server = _PagedServer(total=5, page_size=2)

        sources = FeedApi(cast(MagpieClient, server)).list_sources("f1")

        self.assertEqual([s.id for s in sources], [f"src{n:03d}" for n in range(5)])
        self.assertEqual(len(server.calls), 3)
        self.assertTrue(all(call["limit"] == SOURCES_PAGE_SIZE for call in server.calls))
        self.assertEqual([call.get("after") for call in server.calls], [None, "src001", "src003"])

    def test_an_empty_feed_is_one_request(self) -> None:
        server = _PagedServer(total=0, page_size=2)

        self.assertEqual(FeedApi(cast(MagpieClient, server)).list_sources("f1"), [])
        self.assertEqual(len(server.calls), 1)


if __name__ == "__main__":
    unittest.main()
