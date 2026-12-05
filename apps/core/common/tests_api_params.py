"""`parse_limit`: the page size every list endpoint reads from `?limit=`."""

from django.test import SimpleTestCase
from rest_framework.request import Request
from rest_framework.test import APIRequestFactory

from common.api_params import DEFAULT_LIMIT, MAX_LIMIT, parse_limit


def _limit(query: str) -> int:
    return parse_limit(Request(APIRequestFactory().get(f"/v1/feeds{query}")))


class ParseLimitTests(SimpleTestCase):
    def test_absent_is_the_default(self) -> None:
        self.assertEqual(_limit(""), DEFAULT_LIMIT)

    def test_a_size_within_bounds_is_kept(self) -> None:
        self.assertEqual(_limit("?limit=750"), 750)

    def test_above_the_cap_is_clamped_to_it(self) -> None:
        self.assertEqual(MAX_LIMIT, 1000)
        self.assertEqual(_limit("?limit=5000"), MAX_LIMIT)

    def test_zero_or_negative_is_one(self) -> None:
        self.assertEqual(_limit("?limit=0"), 1)
        self.assertEqual(_limit("?limit=-3"), 1)

    def test_garbage_is_the_default(self) -> None:
        self.assertEqual(_limit("?limit=lots"), DEFAULT_LIMIT)
