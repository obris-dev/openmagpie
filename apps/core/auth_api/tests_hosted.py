"""A hosted deployment refuses every way to obtain or extend a session: signup,
login, the CLI's device handshake, both refresh endpoints, and minting a CLI
token. Self-hosted behavior is covered by the other auth tests."""

from io import StringIO

from django.core.management import call_command
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from auth_api.constants import AuthErrorCode
from auth_api.cookies import AUTH_COOKIE_NAME, REFRESH_COOKIE_NAME
from auth_api.operations.signup import SignupOperation
from auth_api.services.tokens import TokenService
from openmagpie_schema.instance import DeploymentMode

_CREDENTIALS = {"email": "hosted@example.com", "password": "Str0ng-Passw0rd!"}


@override_settings(OPENMAGPIE_DEPLOYMENT=DeploymentMode.HOSTED)
class HostedDeploymentTests(TestCase):
    def _assert_refused(self, path: str, data: dict | None = None, client: APIClient | None = None) -> None:
        response = (client or APIClient()).post(path, data or {}, format="json")

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["error"], AuthErrorCode.HOSTED_DEPLOYMENT)
        self.assertNotIn(AUTH_COOKIE_NAME, response.cookies)
        self.assertNotIn(REFRESH_COOKIE_NAME, response.cookies)

    def test_signup_is_refused(self) -> None:
        self._assert_refused("/v1/auth/signup", _CREDENTIALS)

    def test_login_is_refused(self) -> None:
        self._assert_refused("/v1/auth/login", _CREDENTIALS)

    def test_the_cli_handshake_is_refused(self) -> None:
        self._assert_refused("/v1/auth/device-sessions")

    def test_a_stale_session_cookie_still_gets_the_hosted_refusal(self) -> None:
        stale = APIClient()
        stale.cookies[AUTH_COOKIE_NAME] = "revoked-or-expired"

        self._assert_refused("/v1/auth/login", _CREDENTIALS, client=stale)

    def _existing_session(self) -> tuple[str, str]:
        """A user and token pair from before the deployment went hosted."""
        call_command("bootstrap_oauth_app", stdout=StringIO())
        with override_settings(OPENMAGPIE_DEPLOYMENT=DeploymentMode.SELF_HOSTED):
            user = SignupOperation(email=_CREDENTIALS["email"], password=_CREDENTIALS["password"]).run()
        access, refresh, _ = TokenService.Global.mint_pair(user)
        return access.token, refresh.token

    def test_an_existing_browser_session_cannot_be_refreshed(self) -> None:
        _, refresh = self._existing_session()
        browser = APIClient()
        browser.cookies[REFRESH_COOKIE_NAME] = refresh

        self._assert_refused("/v1/auth/session/refresh", client=browser)

    def test_an_existing_cli_login_cannot_be_refreshed(self) -> None:
        _, refresh = self._existing_session()

        self._assert_refused("/v1/auth/tokens/refresh", {"refresh_token": refresh})

    def test_an_existing_session_cannot_mint_a_cli_token(self) -> None:
        access, _ = self._existing_session()
        bearer = APIClient()
        bearer.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")

        self._assert_refused("/v1/auth/cli-tokens", {"name": "laptop"}, client=bearer)

    def test_an_existing_session_can_still_list_its_cli_tokens(self) -> None:
        # Cleanup stays open: listing is how a user finds a token to revoke.
        access, _ = self._existing_session()
        bearer = APIClient()
        bearer.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")

        self.assertEqual(bearer.get("/v1/auth/cli-tokens").status_code, 200)

    def test_signup_works_when_self_hosted(self) -> None:
        call_command("bootstrap_oauth_app", stdout=StringIO())
        with override_settings(OPENMAGPIE_DEPLOYMENT=DeploymentMode.SELF_HOSTED):
            response = APIClient().post("/v1/auth/signup", _CREDENTIALS, format="json")

        self.assertEqual(response.status_code, 201)
