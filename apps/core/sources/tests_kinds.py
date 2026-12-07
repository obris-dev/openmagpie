"""`GET /v1/source-kinds`: every registered kind, ready or what it needs."""

from django.test import TestCase
from rest_framework.test import APIClient

from auth_api.operations.signup import SignupOperation
from openmagpie_schema.source_kinds import SourceKindListResponse

URL = "/v1/source-kinds"


class SourceKindListViewTests(TestCase):
    def setUp(self):
        user = SignupOperation(email="kinds@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=user)

    def kinds(self) -> dict:
        res = self.client.get(URL)
        self.assertEqual(res.status_code, 200, res.content)
        return {item.kind: item for item in SourceKindListResponse.model_validate(res.json()).items}

    def test_lists_every_builtin_kind(self):
        kinds = self.kinds()
        for kind in ("reddit_subreddit", "rss", "hn_feed", "hn_comment", "youtube_search", "twitter_search"):
            self.assertIn(kind, kinds)
        self.assertTrue(kinds["rss"].ready)
        self.assertEqual(kinds["rss"].setup, "")

    def test_a_missing_setting_needs_setup(self):
        with self.settings(PRODUCT_HUNT_TOKEN=""):
            product_hunt = self.kinds()["producthunt_launches"]
        self.assertFalse(product_hunt.ready)
        self.assertIn("PRODUCT_HUNT_TOKEN", product_hunt.setup)

    def test_x_without_cookies_needs_setup(self):
        with self.settings(
            TWITTER_COOKIES_JSON="",
            TWITTER_COOKIE_AUTH_TOKEN="",
            TWITTER_COOKIE_CT0="",
            TWITTER_COOKIES_FILE="",
            TWITTER_CREDENTIALS_DIR="/nonexistent",
        ):
            x = self.kinds()["twitter_search"]
        self.assertFalse(x.ready)
        self.assertIn("TWITTER_COOKIES_JSON", x.setup)

    def test_x_with_cookies_is_ready(self):
        with self.settings(TWITTER_COOKIE_AUTH_TOKEN="token", TWITTER_COOKIE_CT0="ct0"):
            self.assertTrue(self.kinds()["twitter_search"].ready)

    def test_requires_sign_in(self):
        self.assertIn(APIClient().get(URL).status_code, (401, 403))
