"""The startup check that the web app's host can see the session cookie."""

from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase, override_settings

from common.session_scope import check_session_cookie_scope
from openmagpie_schema.instance import DeploymentMode

_SPLIT = {"BASE_URL": "https://api.example.com", "APP_BASE_URL": "https://app.example.com"}


class SessionCookieScopeTests(SimpleTestCase):
    @override_settings(BASE_URL="http://localhost:8000", APP_BASE_URL="http://localhost:3001", AUTH_COOKIE_DOMAIN=None)
    def test_one_host_on_different_ports_passes(self) -> None:
        check_session_cookie_scope()

    @override_settings(**_SPLIT, AUTH_COOKIE_DOMAIN=None)
    def test_split_hosts_without_a_cookie_domain_refuse_and_name_the_fix(self) -> None:
        with self.assertRaisesMessage(ImproperlyConfigured, "Set AUTH_COOKIE_DOMAIN=.example.com"):
            check_session_cookie_scope()

    @override_settings(**_SPLIT, AUTH_COOKIE_DOMAIN=".example.com")
    def test_split_hosts_with_a_covering_cookie_domain_pass(self) -> None:
        check_session_cookie_scope()

    @override_settings(**_SPLIT, AUTH_COOKIE_DOMAIN="example.com")
    def test_a_cookie_domain_without_the_leading_dot_also_covers(self) -> None:
        check_session_cookie_scope()

    @override_settings(**_SPLIT, AUTH_COOKIE_DOMAIN=".other.com")
    def test_a_cookie_domain_that_misses_a_host_refuses_and_names_it(self) -> None:
        with self.assertRaisesMessage(ImproperlyConfigured, "AUTH_COOKIE_DOMAIN='.other.com' does not cover both"):
            check_session_cookie_scope()

    @override_settings(BASE_URL="https://api.foo.com", APP_BASE_URL="https://app.bar.com", AUTH_COOKIE_DOMAIN=None)
    def test_hosts_with_no_shared_domain_refuse_and_say_use_one_domain(self) -> None:
        with self.assertRaisesMessage(ImproperlyConfigured, "from one host, or from subdomains of one domain"):
            check_session_cookie_scope()

    @override_settings(**_SPLIT, AUTH_COOKIE_DOMAIN=None, OPENMAGPIE_DEPLOYMENT=DeploymentMode.HOSTED)
    def test_a_hosted_deployment_is_exempt(self) -> None:
        check_session_cookie_scope()
