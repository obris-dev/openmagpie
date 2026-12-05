"""The browser session's refresh cookie: login sets it, `/v1/auth/session/refresh`
rotates it, logout revokes it. Driven through real cookies and an Origin
header, so the cookie Origin check and the auth-class bypass are exercised."""

from datetime import timedelta
from io import StringIO
from unittest import mock

from django.conf import settings
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from oauth2_provider.models import AccessToken, RefreshToken
from rest_framework.test import APIClient

from auth_api.constants import AuthErrorCode
from auth_api.cookies import AUTH_COOKIE_NAME, REFRESH_COOKIE_NAME, refresh_cookie_path
from auth_api.operations.signup import SignupOperation
from auth_api.services.tokens import ROTATION_GRACE_SECONDS, TokenService, refresh_ttl_seconds
from common.locks import refresh_token_lock

_EMAIL = "refresh@example.com"
_PASSWORD = "Str0ng-Passw0rd!"


class SessionRefreshTests(TestCase):
    def setUp(self) -> None:
        call_command("bootstrap_oauth_app", stdout=StringIO())
        SignupOperation(email=_EMAIL, password=_PASSWORD).run()
        self.origin = settings.APP_BASE_URL.rstrip("/")
        self.browser = APIClient(HTTP_ORIGIN=self.origin)
        response = self.browser.post("/v1/auth/login", {"email": _EMAIL, "password": _PASSWORD}, format="json")
        self.assertEqual(response.status_code, 200)

    def _cookie(self, name: str) -> str:
        return self.browser.cookies[name].value

    def test_login_sets_both_cookies(self) -> None:
        refresh = RefreshToken.objects.get(token=self._cookie(REFRESH_COOKIE_NAME))
        self.assertEqual(refresh.access_token.token, self._cookie(AUTH_COOKIE_NAME))
        self.assertTrue(self.browser.cookies[REFRESH_COOKIE_NAME]["httponly"])

    def test_refresh_rotates_both_cookies(self) -> None:
        old_access, old_refresh = self._cookie(AUTH_COOKIE_NAME), self._cookie(REFRESH_COOKIE_NAME)

        response = self.browser.post("/v1/auth/session/refresh")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["user"]["email"], _EMAIL)
        self.assertNotEqual(self._cookie(AUTH_COOKIE_NAME), old_access)
        self.assertNotEqual(self._cookie(REFRESH_COOKIE_NAME), old_refresh)
        self.assertIsNotNone(RefreshToken.objects.get(token=old_refresh).revoked)
        grace_end = timezone.now() + timedelta(seconds=ROTATION_GRACE_SECONDS)
        self.assertLessEqual(AccessToken.objects.get(token=old_access).expires, grace_end)
        self.assertEqual(self.browser.get("/v1/auth/me").status_code, 200)

    def test_refresh_works_after_the_access_cookie_lapsed(self) -> None:
        del self.browser.cookies[AUTH_COOKIE_NAME]

        self.assertEqual(self.browser.get("/v1/auth/me").status_code, 401)
        self.assertEqual(self.browser.post("/v1/auth/session/refresh").status_code, 200)
        self.assertEqual(self.browser.get("/v1/auth/me").status_code, 200)

    def test_refresh_with_a_dead_access_cookie_still_rotates(self) -> None:
        self.browser.cookies[AUTH_COOKIE_NAME] = "revoked-or-expired"

        self.assertEqual(self.browser.post("/v1/auth/session/refresh").status_code, 200)

    def _rotate_away(self) -> tuple[str, str]:
        """Refresh once, returning the (access, refresh) pair that rotated away."""
        old = (self._cookie(AUTH_COOKIE_NAME), self._cookie(REFRESH_COOKIE_NAME))
        self.assertEqual(self.browser.post("/v1/auth/session/refresh").status_code, 200)
        return old

    def test_the_old_token_presented_again_right_away_keeps_the_session(self) -> None:
        _, old_refresh = self._rotate_away()
        new_refresh = self._cookie(REFRESH_COOKIE_NAME)
        late = APIClient(HTTP_ORIGIN=self.origin)
        late.cookies[REFRESH_COOKIE_NAME] = old_refresh

        response = late.post("/v1/auth/session/refresh")

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"], AuthErrorCode.REFRESH_IN_FLIGHT)
        self.assertNotIn(REFRESH_COOKIE_NAME, response.cookies)
        self.assertNotIn(AUTH_COOKIE_NAME, response.cookies)
        self.assertIsNone(RefreshToken.objects.get(token=new_refresh).revoked)
        self.assertEqual(self.browser.post("/v1/auth/session/refresh").status_code, 200)

    def test_a_request_in_flight_with_the_old_access_token_still_lands(self) -> None:
        old_access, _ = self._rotate_away()
        peer = APIClient()
        peer.cookies[AUTH_COOKIE_NAME] = old_access

        self.assertEqual(peer.get("/v1/auth/me").status_code, 200)

    def test_a_replay_after_the_grace_window_is_refused_and_clears_cookies(self) -> None:
        _, old_refresh = self._rotate_away()
        long_ago = timezone.now() - timedelta(seconds=ROTATION_GRACE_SECONDS + 1)
        RefreshToken.objects.filter(token=old_refresh).update(revoked=long_ago)
        self.browser.cookies[REFRESH_COOKIE_NAME] = old_refresh

        response = self.browser.post("/v1/auth/session/refresh")

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["error"], AuthErrorCode.REVOKED_REFRESH_TOKEN)
        self.assertEqual(self.browser.cookies[REFRESH_COOKIE_NAME].value, "")
        self.assertEqual(self.browser.cookies[AUTH_COOKIE_NAME].value, "")

    def test_a_rotation_that_read_a_stale_row_mints_nothing(self) -> None:
        refresh = self._cookie(REFRESH_COOKIE_NAME)
        stale = RefreshToken.objects.select_related("user").get(token=refresh)
        # Another rotation revokes the row after this one read it (and minted
        # its successor), as when the cache lock is lost: the conditional
        # revoke must refuse to mint.
        RefreshToken.objects.filter(token=refresh).update(revoked=timezone.now())
        TokenService.Global.mint_pair(stale.user, family=stale.token_family)
        pairs_before = RefreshToken.objects.count()
        with mock.patch.object(RefreshToken.objects, "select_related") as select_related:
            select_related.return_value.get.return_value = stale
            response = self.browser.post("/v1/auth/session/refresh")

        self.assertEqual(response.status_code, 409)
        self.assertEqual(RefreshToken.objects.count(), pairs_before)

    def _age_refresh_token(self, seconds: int) -> str:
        refresh = self._cookie(REFRESH_COOKIE_NAME)
        RefreshToken.objects.filter(token=refresh).update(created=timezone.now() - timedelta(seconds=seconds))
        return refresh

    def test_an_expired_refresh_token_is_refused_and_clears_cookies(self) -> None:
        self._age_refresh_token(refresh_ttl_seconds() + 1)
        pairs_before = RefreshToken.objects.count()

        response = self.browser.post("/v1/auth/session/refresh")

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["error"], AuthErrorCode.EXPIRED_REFRESH_TOKEN)
        self.assertEqual(self.browser.cookies[REFRESH_COOKIE_NAME].value, "")
        self.assertEqual(self.browser.cookies[AUTH_COOKIE_NAME].value, "")
        self.assertEqual(RefreshToken.objects.count(), pairs_before)

    def test_a_refresh_token_just_inside_its_lifetime_still_rotates(self) -> None:
        self._age_refresh_token(refresh_ttl_seconds() - 60)

        self.assertEqual(self.browser.post("/v1/auth/session/refresh").status_code, 200)

    def test_the_cli_refresh_refuses_an_expired_token_too(self) -> None:
        refresh = self._age_refresh_token(refresh_ttl_seconds() + 1)

        response = APIClient().post("/v1/auth/tokens/refresh", {"refresh_token": refresh}, format="json")

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["error"], AuthErrorCode.EXPIRED_REFRESH_TOKEN)

    def test_the_refresh_cookie_lives_as_long_as_the_token(self) -> None:
        self.assertEqual(self.browser.cookies[REFRESH_COOKIE_NAME]["max-age"], refresh_ttl_seconds())

    @override_settings(AUTH_COOKIE_DOMAIN=".example.com")
    def test_both_cookies_are_set_and_deleted_on_the_configured_domain(self) -> None:
        login = APIClient(HTTP_ORIGIN=self.origin).post(
            "/v1/auth/login", {"email": _EMAIL, "password": _PASSWORD}, format="json"
        )
        logout = self.browser.post("/v1/auth/session/logout")

        for response in (login, logout):
            for name in (AUTH_COOKIE_NAME, REFRESH_COOKIE_NAME):
                self.assertEqual(response.cookies[name]["domain"], ".example.com")
            self.assertEqual(response.cookies[AUTH_COOKIE_NAME]["path"], "/")
            self.assertEqual(response.cookies[REFRESH_COOKIE_NAME]["path"], refresh_cookie_path())
        self.assertEqual(logout.cookies[REFRESH_COOKIE_NAME]["max-age"], 0)

    def test_logging_in_with_a_dead_session_cookie_succeeds_first_time(self) -> None:
        stale = APIClient(HTTP_ORIGIN=self.origin)
        stale.cookies[AUTH_COOKIE_NAME] = "revoked-or-expired"

        response = stale.post("/v1/auth/login", {"email": _EMAIL, "password": _PASSWORD}, format="json")

        self.assertEqual(response.status_code, 200)

    def test_a_rotation_in_flight_answers_409_and_keeps_cookies(self) -> None:
        refresh = self._cookie(REFRESH_COOKIE_NAME)
        with refresh_token_lock(refresh):
            response = self.browser.post("/v1/auth/session/refresh")

        self.assertEqual(response.status_code, 409)
        self.assertNotIn(REFRESH_COOKIE_NAME, response.cookies)
        self.assertIsNone(RefreshToken.objects.get(token=refresh).revoked)

    def test_refresh_without_a_cookie_is_401(self) -> None:
        response = APIClient(HTTP_ORIGIN=self.origin).post("/v1/auth/session/refresh")

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["error"], AuthErrorCode.MISSING_REFRESH_TOKEN)

    def test_refresh_from_a_foreign_origin_is_refused(self) -> None:
        refresh = self._cookie(REFRESH_COOKIE_NAME)
        self.browser.credentials(HTTP_ORIGIN="https://attacker.example")

        response = self.browser.post("/v1/auth/session/refresh")

        self.assertEqual(response.status_code, 403)
        self.assertIsNone(RefreshToken.objects.get(token=refresh).revoked)

    def test_logout_after_the_access_cookie_lapsed_revokes_the_refresh_token(self) -> None:
        refresh = self._cookie(REFRESH_COOKIE_NAME)
        del self.browser.cookies[AUTH_COOKIE_NAME]

        response = self.browser.post("/v1/auth/session/logout")

        self.assertEqual(response.status_code, 200)
        self.assertIsNotNone(RefreshToken.objects.get(token=refresh).revoked)
        self.assertEqual(self.browser.cookies[REFRESH_COOKIE_NAME].value, "")
        self.assertEqual(self.browser.post("/v1/auth/session/refresh").status_code, 401)

    def test_logout_from_a_foreign_origin_is_refused(self) -> None:
        refresh = self._cookie(REFRESH_COOKIE_NAME)
        self.browser.credentials(HTTP_ORIGIN="https://attacker.example")

        self.assertEqual(self.browser.post("/v1/auth/session/logout").status_code, 403)
        self.assertIsNone(RefreshToken.objects.get(token=refresh).revoked)

    def test_a_cross_site_logout_without_cookies_clears_nothing(self) -> None:
        # A cross-site form POST carries no SameSite=Lax cookies. It must not
        # get cookie deletes back, or it signs the victim out of this browser.
        cross_site = APIClient(HTTP_ORIGIN="https://attacker.example")

        response = cross_site.post("/v1/auth/session/logout")

        self.assertEqual(response.status_code, 403)
        self.assertNotIn(AUTH_COOKIE_NAME, response.cookies)
        self.assertNotIn(REFRESH_COOKIE_NAME, response.cookies)

    def test_bearer_logout_needs_no_origin(self) -> None:
        refresh = self._cookie(REFRESH_COOKIE_NAME)
        access = RefreshToken.objects.get(token=refresh).access_token.token
        bearer = APIClient()
        bearer.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")

        self.assertEqual(bearer.post("/v1/auth/logout").status_code, 200)
        self.assertFalse(AccessToken.objects.filter(token=access).exists())
