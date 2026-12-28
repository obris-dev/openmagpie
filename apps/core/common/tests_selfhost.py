"""A self-hosted install (DJANGO_ENV=selfhost): one address behind its proxy,
reached by whatever IP or name its owner uses. The settings module's
defaults, links into the app and the cookie check built from the request,
session cookies Secure only over HTTPS, who can sign up, and what its setup
service runs."""

import json
import os
import subprocess
import sys
from io import StringIO
from pathlib import Path
from typing import Any
from unittest import mock

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import DatabaseError, connection
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from oauth2_provider.models import get_application_model
from rest_framework.exceptions import PermissionDenied
from rest_framework.test import APIClient

from accounts.constants import AccountsSignup
from accounts.services import UserService
from auth_api.authentication import enforce_cookie_origin
from auth_api.cookies import AUTH_COOKIE_NAME
from auth_api.operations.signup import SignupOperation
from auth_api.services.tokens import CLI_APPLICATION_NAME
from openmagpie_schema.instance import DeploymentMode

CORE_DIR = Path(__file__).resolve().parents[1]
PASSWORD = "Str0ng-Passw0rd!"
FERNET_KEY = "c2VsZmhvc3QtdGVzdC1rZXktMDAwMDAwMDAwMDAwMDA="
# What the install's proxy (Caddy) sends along: the address and scheme the browser used.
BEHIND_PROXY: dict[str, Any] = {"HTTP_X_FORWARDED_HOST": "192.168.1.50", "HTTP_X_FORWARDED_PROTO": "http"}
SELFHOST_REQUESTS = {
    "APP_BASE_URL": "",
    "BASE_URL": "",
    "ALLOWED_HOSTS": ["*"],
    "USE_X_FORWARDED_HOST": True,
    "SECURE_PROXY_SSL_HEADER": ("HTTP_X_FORWARDED_PROTO", "https"),
    "CORS_ALLOWED_ORIGINS": [],
}


def _selfhost_settings(**env: str) -> dict:
    """The selfhost module's settings as a fresh process loads them, with only
    the env an install must set."""
    code = (
        "import json, django; django.setup(); from django.conf import settings as s; "
        "print(json.dumps({'hosts': s.ALLOWED_HOSTS, 'secure': s.AUTH_COOKIE_SECURE, 'app': s.APP_BASE_URL, "
        "'signup': s.ACCOUNTS_SIGNUP, 'debug': s.DEBUG, 'dev': s.IS_DEV, 'selfhost': s.IS_SELFHOST}))"
    )
    keep = {k: v for k, v in os.environ.items() if k.startswith(("POSTGRES_", "PATH", "HOME", "UV_", "VIRTUAL_ENV"))}
    run_env = {
        **keep,
        "DJANGO_ENV": "selfhost",
        "DJANGO_SETTINGS_MODULE": "conf.settings.selfhost",
        "DJANGO_SECRET_KEY": "selfhost-test",
        "SECRETS_ENCRYPTION_KEY": FERNET_KEY,
        "ENGINE_BASE_URL": "http://llm.invalid/v1",
        **env,
    }
    out = subprocess.run([sys.executable, "-c", code], cwd=CORE_DIR, env=run_env, capture_output=True, text=True)
    assert out.returncode == 0, f"the selfhost settings didn't load:\n{out.stderr}"
    return json.loads(out.stdout.strip().splitlines()[-1])


class SelfhostSettingsTests(SimpleTestCase):
    def test_the_install_boots_with_only_its_own_settings(self) -> None:
        loaded = _selfhost_settings()
        self.assertEqual(loaded["hosts"], ["*"])  # any address it's reached at
        self.assertIsNone(loaded["secure"])  # Secure cookies over HTTPS only
        self.assertEqual(loaded["app"], "")  # links come from the request
        self.assertEqual(loaded["signup"], AccountsSignup.OPEN)
        self.assertFalse(loaded["debug"])
        self.assertFalse(loaded["dev"])
        self.assertTrue(loaded["selfhost"])

    def test_named_hosts_are_served_with_the_installs_own(self) -> None:
        # Its health check calls 127.0.0.1 and the web app's server calls `core`.
        self.assertEqual(
            _selfhost_settings(ALLOWED_HOSTS="magpie.example.com")["hosts"],
            ["magpie.example.com", "core", "localhost", "127.0.0.1"],
        )


class PrepareDatabaseTests(TestCase):
    """What a self-hosted install's `setup` service runs before core serves."""

    def test_it_makes_a_missing_cache_table_and_the_cli_sign_in_app(self) -> None:
        # The test database already has the cache table; drop it (Postgres rolls
        # the DDL back with the test) so the command has to make it.
        with connection.cursor() as cursor:
            cursor.execute(f"DROP TABLE {settings.CACHE_LOCATION}")
        call_command("prepare_database", stdout=StringIO())
        self.assertIn(settings.CACHE_LOCATION, connection.introspection.table_names())
        self.assertTrue(get_application_model().objects.filter(name=CLI_APPLICATION_NAME).exists())
        # Again, on a database that already has everything.
        call_command("prepare_database", stdout=StringIO())
        self.assertEqual(get_application_model().objects.filter(name=CLI_APPLICATION_NAME).count(), 1)

    def test_it_migrates_first_and_a_failing_step_stops_the_rest(self) -> None:
        ran: list[str] = []

        def step(name: str, *args: Any, **options: Any) -> None:
            ran.append(name)
            if name == "migrate":
                self.assertFalse(options["interactive"])
                if fail:
                    raise CommandError("the migration failed")

        fail = False
        with mock.patch("common.management.commands.prepare_database.call_command", side_effect=step):
            call_command("prepare_database", stdout=StringIO())
            self.assertEqual(ran, ["migrate", "createcachetable", "bootstrap_oauth_app", "seed_llm_connections"])
            ran.clear()
            fail = True
            with self.assertRaises(CommandError):
                call_command("prepare_database", stdout=StringIO())
        self.assertEqual(ran, ["migrate"])


@override_settings(**SELFHOST_REQUESTS)
class SameOriginTests(TestCase):
    def setUp(self) -> None:
        call_command("bootstrap_oauth_app", stdout=StringIO())

    def test_the_cli_sign_in_link_is_the_address_the_cli_reached(self) -> None:
        started = APIClient().post("/v1/auth/device-sessions", {}, format="json", **BEHIND_PROXY).json()
        self.assertTrue(
            started["authorize_url"].startswith("http://192.168.1.50/auth/device/"), started["authorize_url"]
        )

    def test_a_browser_post_from_the_installs_own_address_passes_the_cookie_check(self) -> None:
        own = RequestFactory().post("/v1/watches", HTTP_ORIGIN="http://192.168.1.50", **BEHIND_PROXY)
        enforce_cookie_origin(own)  # no refusal
        elsewhere = RequestFactory().post("/v1/watches", HTTP_ORIGIN="http://evil.example", **BEHIND_PROXY)
        with self.assertRaises(PermissionDenied):
            enforce_cookie_origin(elsewhere)

    @override_settings(
        APP_BASE_URL="https://app.example.com",
        ALLOWED_HOSTS=["testserver"],
        USE_X_FORWARDED_HOST=False,
    )
    def test_a_server_with_its_own_domains_ignores_a_forged_forwarded_host(self) -> None:
        # Not behind the install's proxy (cloud): X-Forwarded-Host doesn't make
        # another origin this server's own.
        forged = RequestFactory().post(
            "/v1/watches", HTTP_ORIGIN="http://evil.example", HTTP_X_FORWARDED_HOST="evil.example"
        )
        with self.assertRaises(PermissionDenied):
            enforce_cookie_origin(forged)

    @override_settings(AUTH_COOKIE_SECURE=None)
    def test_session_cookies_are_secure_exactly_over_https(self) -> None:
        SignupOperation(email="owner@example.com", password=PASSWORD).run()
        body = {"email": "owner@example.com", "password": PASSWORD}
        plain = APIClient().post("/v1/auth/login", body, format="json", **BEHIND_PROXY)
        self.assertEqual(plain.status_code, 200, plain.content)
        self.assertFalse(plain.cookies[AUTH_COOKIE_NAME]["secure"])
        https = {**BEHIND_PROXY, "HTTP_X_FORWARDED_PROTO": "https"}
        secured = APIClient().post("/v1/auth/login", body, format="json", **https)
        self.assertTrue(secured.cookies[AUTH_COOKIE_NAME]["secure"])


class SignupModeTests(TestCase):
    def setUp(self) -> None:
        call_command("bootstrap_oauth_app", stdout=StringIO())
        self.client = APIClient()

    def _signup(self, email: str):
        return self.client.post("/v1/auth/signup", {"email": email, "password": PASSWORD}, format="json")

    def _instance(self) -> dict:
        return self.client.get("/v1/instance").json()

    def test_a_fresh_server_says_it_has_no_account_yet(self) -> None:
        self.assertEqual(self._instance(), {"deployment": "self_hosted", "signup_open": True, "first_account": True})
        self.assertEqual(self._signup("owner@example.com").status_code, 201)
        self.assertEqual(self._instance()["first_account"], False)

    def test_open_sign_up_takes_everyone(self) -> None:
        self.assertEqual(self._signup("owner@example.com").status_code, 201)
        self.assertEqual(self._signup("friend@example.com").status_code, 201)
        self.assertTrue(self._instance()["signup_open"])

    @override_settings(OPENMAGPIE_DEPLOYMENT=DeploymentMode.HOSTED)
    def test_the_hosted_site_says_it_takes_no_accounts_without_reading_the_database(self) -> None:
        with self.assertNumQueries(0):
            info = self._instance()
        self.assertEqual(info, {"deployment": "hosted", "signup_open": False, "first_account": False})

    def test_an_unreadable_database_says_so_instead_of_guessing(self) -> None:
        with mock.patch.object(UserService.Global, "any_exist", side_effect=DatabaseError("down")):
            info = self._instance()
        self.assertEqual(info, {"deployment": "self_hosted", "signup_open": None, "first_account": None})

    @override_settings(ACCOUNTS_SIGNUP=AccountsSignup.FIRST)
    def test_a_closed_sign_up_refuses_before_reading_what_was_sent(self) -> None:
        SignupOperation(email="owner@example.com", password=PASSWORD).run()
        refused = self.client.post("/v1/auth/signup", {"email": "not an email"}, format="json")
        self.assertEqual(refused.status_code, 403, refused.content)
        self.assertEqual(refused.json()["error"], "signup_closed")

    @override_settings(ACCOUNTS_SIGNUP=AccountsSignup.FIRST)
    def test_first_only_closes_once_the_server_has_its_owner(self) -> None:
        self.assertTrue(self._instance()["signup_open"])
        self.assertEqual(self._signup("owner@example.com").status_code, 201)
        refused = self._signup("stranger@example.com")
        self.assertEqual(refused.status_code, 403, refused.content)
        self.assertEqual(refused.json()["error"], "signup_closed")
        self.assertIn("Sign-up is closed", refused.json()["detail"])
        self.assertFalse(self._instance()["signup_open"])
