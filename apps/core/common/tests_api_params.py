"""`parse_limit` and `parse_after`: the page size and the cursor every list
endpoint reads from `?limit=` and `?after=`."""

from urllib.parse import quote

import ulid
from django.test import SimpleTestCase
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.test import APIRequestFactory

from common.api_params import DEFAULT_LIMIT, MAX_LIMIT, parse_after, parse_limit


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


def _after(query: str) -> str | None:
    return parse_after(Request(APIRequestFactory().get(f"/v1/watches{query}")))


class ParseAfterTests(SimpleTestCase):
    def test_absent_or_empty_is_none(self) -> None:
        self.assertIsNone(_after(""))
        self.assertIsNone(_after("?after="))

    def test_an_id_is_kept(self) -> None:
        cursor = ulid.ulid()
        self.assertEqual(_after(f"?after={cursor}"), cursor)

    def test_anything_else_is_refused_under_after(self) -> None:
        for bad in ("lots", "\x00", quote(ulid.ulid() + "\x00")):
            with self.subTest(after=bad), self.assertRaises(ValidationError) as refused:
                _after(f"?after={bad}")
            self.assertEqual(list(refused.exception.detail), ["after"])
