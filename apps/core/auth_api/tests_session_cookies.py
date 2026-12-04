"""Where the browser session cookies live: the access cookie on `/`, the
refresh cookie only on the auth routes, the `auth_session` hint on `/`, and
the legacy path-`/` `refresh_token` read once and cleared."""

from io import StringIO

from django.conf import settings
from django.core.management import call_command
from django.http import HttpResponse
from django.test import TestCase
from django.urls import get_resolver
from rest_framework.test import APIClient

from auth_api.cookies import (
    AUTH_COOKIE_NAME,
    LEGACY_REFRESH_COOKIE_NAME,
    REFRESH_COOKIE_NAME,
    SESSION_HINT_COOKIE_NAME,
    SESSION_HINT_VALUE,
    refresh_cookie_path,
)
from auth_api.operations.signup import SignupOperation
from auth_api.services.tokens import TokenService, refresh_ttl_seconds

_EMAIL = "cookies@example.com"
_PASSWORD = "Str0ng-Passw0rd!"


class SessionCookieLayoutTests(TestCase):
    def setUp(self) -> None:
        call_command("bootstrap_oauth_app", stdout=StringIO())
        self.user = SignupOperation(email=_EMAIL, password=_PASSWORD).run()
        self.origin = settings.APP_BASE_URL.rstrip("/")

    def _login(self) -> tuple[APIClient, HttpResponse]:
        browser = APIClient(HTTP_ORIGIN=self.origin)
        response = browser.post("/v1/auth/login", {"email": _EMAIL, "password": _PASSWORD}, format="json")
        self.assertEqual(response.status_code, 200)
        return browser, response

    def test_login_scopes_the_refresh_cookie_to_the_auth_routes(self) -> None:
        _, response = self._login()

        self.assertEqual(refresh_cookie_path(), "/v1/auth/session")
        self.assertEqual(response.cookies[REFRESH_COOKIE_NAME]["path"], "/v1/auth/session")
        self.assertEqual(response.cookies[AUTH_COOKIE_NAME]["path"], "/")

    def test_only_the_session_routes_fall_under_the_refresh_cookie_path(self) -> None:
        """A cookie path is a prefix match: no other route may sit under it, or
        the refresh token would travel there too."""
        prefix = refresh_cookie_path().lstrip("/")
        routes = {str(p.pattern) for r in get_resolver().url_patterns for p in getattr(r, "url_patterns", [r])}
        under = sorted(r for r in routes if r.lstrip("^").startswith(prefix.removeprefix("v1/auth/")))

        self.assertEqual(refresh_cookie_path(), "/v1/auth/session")
        self.assertTrue(under, "expected the session routes to be found")
        self.assertTrue(all("session/refresh" in r or "session/logout" in r for r in under), under)

    def test_login_sets_the_session_hint_for_as_long_as_the_refresh_cookie(self) -> None:
        _, response = self._login()

        hint = response.cookies[SESSION_HINT_COOKIE_NAME]
        self.assertEqual(hint.value, SESSION_HINT_VALUE)
        self.assertEqual(hint["path"], "/")
        self.assertEqual(hint["max-age"], refresh_ttl_seconds())
        self.assertTrue(hint["httponly"])

    def test_logout_clears_the_refresh_cookie_hint_and_legacy_cookie(self) -> None:
        browser, _ = self._login()

        response = browser.post("/v1/auth/session/logout")

        for name in (REFRESH_COOKIE_NAME, SESSION_HINT_COOKIE_NAME, LEGACY_REFRESH_COOKIE_NAME):
            self.assertEqual(response.cookies[name].value, "")
            self.assertEqual(response.cookies[name]["max-age"], 0)
        self.assertEqual(response.cookies[REFRESH_COOKIE_NAME]["path"], "/v1/auth/session")
        self.assertEqual(response.cookies[LEGACY_REFRESH_COOKIE_NAME]["path"], "/")

    def test_a_legacy_refresh_cookie_still_resumes_the_session_and_is_migrated(self) -> None:
        _, refresh, _ = TokenService.Global.mint_pair(self.user)
        browser = APIClient(HTTP_ORIGIN=self.origin)
        browser.cookies[LEGACY_REFRESH_COOKIE_NAME] = refresh.token

        response = browser.post("/v1/auth/session/refresh")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.cookies[REFRESH_COOKIE_NAME]["path"], "/v1/auth/session")
        self.assertEqual(response.cookies[LEGACY_REFRESH_COOKIE_NAME].value, "")
        self.assertEqual(response.cookies[SESSION_HINT_COOKIE_NAME].value, SESSION_HINT_VALUE)
        self.assertEqual(browser.get("/v1/auth/me").status_code, 200)

    def test_the_new_refresh_cookie_wins_over_a_legacy_one(self) -> None:
        browser, _ = self._login()
        browser.cookies[LEGACY_REFRESH_COOKIE_NAME] = "a-stale-rotated-away-token"

        self.assertEqual(browser.post("/v1/auth/session/refresh").status_code, 200)
