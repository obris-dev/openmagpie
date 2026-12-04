"""Refresh-token reuse detection: each sign-in starts a token family, rotation
keeps it, and replaying a rotated-away refresh token after the grace window
revokes the whole family (every holder is signed out)."""

from datetime import timedelta
from io import StringIO

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from oauth2_provider.models import AccessToken, RefreshToken
from rest_framework.test import APIClient

from auth_api.constants import AuthErrorCode
from auth_api.cookies import REFRESH_COOKIE_NAME
from auth_api.operations.signup import SignupOperation
from auth_api.services.tokens import ROTATION_GRACE_SECONDS, TokenService

_EMAIL = "family@example.com"
_PASSWORD = "Str0ng-Passw0rd!"
_REFRESH = "/v1/auth/session/refresh"


class TokenFamilyTests(TestCase):
    def setUp(self) -> None:
        call_command("bootstrap_oauth_app", stdout=StringIO())
        SignupOperation(email=_EMAIL, password=_PASSWORD).run()
        self.client_kwargs = {"HTTP_ORIGIN": "http://localhost:3001"}

    def _sign_in(self) -> APIClient:
        browser = APIClient(**self.client_kwargs)
        response = browser.post("/v1/auth/login", {"email": _EMAIL, "password": _PASSWORD}, format="json")
        self.assertEqual(response.status_code, 200)
        return browser

    @staticmethod
    def _refresh_token(browser: APIClient) -> RefreshToken:
        return RefreshToken.objects.get(token=browser.cookies[REFRESH_COOKIE_NAME].value)

    def _replay_after_grace(self, stolen: str) -> APIClient:
        long_ago = timezone.now() - timedelta(seconds=ROTATION_GRACE_SECONDS + 1)
        RefreshToken.objects.filter(token=stolen).update(revoked=long_ago)
        thief = APIClient(**self.client_kwargs)
        thief.cookies[REFRESH_COOKIE_NAME] = stolen
        return thief

    def test_a_sign_in_starts_a_family_and_rotation_keeps_it(self) -> None:
        browser = self._sign_in()
        family = self._refresh_token(browser).token_family

        self.assertEqual(browser.post(_REFRESH).status_code, 200)

        self.assertIsNotNone(family)
        self.assertEqual(self._refresh_token(browser).token_family, family)

    def test_a_replay_after_the_grace_window_signs_out_the_whole_family(self) -> None:
        browser = self._sign_in()
        stolen = browser.cookies[REFRESH_COOKIE_NAME].value
        self.assertEqual(browser.post(_REFRESH).status_code, 200)
        current = self._refresh_token(browser)

        response = self._replay_after_grace(stolen).post(_REFRESH)

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["error"], AuthErrorCode.REVOKED_REFRESH_TOKEN)
        current.refresh_from_db()
        self.assertIsNotNone(current.revoked)
        self.assertFalse(AccessToken.objects.filter(refresh_token__token_family=current.token_family).exists())
        self.assertEqual(browser.get("/v1/auth/me").status_code, 401)
        self.assertEqual(browser.post(_REFRESH).status_code, 401)

    def test_a_replay_inside_the_grace_window_keeps_the_family(self) -> None:
        browser = self._sign_in()
        stolen = browser.cookies[REFRESH_COOKIE_NAME].value
        self.assertEqual(browser.post(_REFRESH).status_code, 200)
        racer = APIClient(**self.client_kwargs)
        racer.cookies[REFRESH_COOKIE_NAME] = stolen

        self.assertEqual(racer.post(_REFRESH).status_code, 409)

        self.assertIsNone(self._refresh_token(browser).revoked)
        self.assertEqual(browser.get("/v1/auth/me").status_code, 200)

    def test_a_just_logged_out_token_is_refused_not_in_flight(self) -> None:
        browser = self._sign_in()
        logged_out = browser.cookies[REFRESH_COOKIE_NAME].value
        self.assertEqual(browser.post("/v1/auth/session/logout").status_code, 200)
        replay = APIClient(**self.client_kwargs)
        replay.cookies[REFRESH_COOKIE_NAME] = logged_out

        self.assertEqual(replay.post(_REFRESH).status_code, 401)

    def test_another_sign_in_is_a_separate_family(self) -> None:
        laptop, phone = self._sign_in(), self._sign_in()
        stolen = laptop.cookies[REFRESH_COOKIE_NAME].value
        self.assertEqual(laptop.post(_REFRESH).status_code, 200)

        self._replay_after_grace(stolen).post(_REFRESH)

        self.assertNotEqual(self._refresh_token(laptop).token_family, self._refresh_token(phone).token_family)
        self.assertIsNone(self._refresh_token(phone).revoked)
        self.assertEqual(phone.get("/v1/auth/me").status_code, 200)

    def test_a_token_from_before_families_rotates_into_a_new_one(self) -> None:
        browser = self._sign_in()
        RefreshToken.objects.filter(token=browser.cookies[REFRESH_COOKIE_NAME].value).update(token_family=None)

        self.assertEqual(browser.post(_REFRESH).status_code, 200)

        self.assertIsNotNone(self._refresh_token(browser).token_family)

    def test_the_cli_refresh_detects_reuse_too(self) -> None:
        user = SignupOperation(email="cli@example.com", password=_PASSWORD).run()
        _, refresh, _ = TokenService.Global.mint_pair(user)
        first = APIClient().post("/v1/auth/tokens/refresh", {"refresh_token": refresh.token}, format="json")
        newest = RefreshToken.objects.get(token=first.json()["refresh_token"])
        RefreshToken.objects.filter(pk=refresh.pk).update(
            revoked=timezone.now() - timedelta(seconds=ROTATION_GRACE_SECONDS + 1)
        )

        replay = APIClient().post("/v1/auth/tokens/refresh", {"refresh_token": refresh.token}, format="json")

        self.assertEqual(replay.status_code, 401)
        newest.refresh_from_db()
        self.assertIsNotNone(newest.revoked)
