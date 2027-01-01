"""The OpenBower check: one authenticated read, each answer said in words
under its field. (Rotation's tests are the vault's, `vault/tests.py`.)"""

from unittest import mock

import httpx
from django.test import SimpleTestCase

from common.safe_http import SsrfBlocked
from integrations.openbower.operations.check import KEY_REFUSED, OpenBowerCheckOperation
from openmagpie_schema.connection_checks import ConnectionCheckResponse
from openmagpie_schema.connections import OpenBowerSettings

SETTINGS = OpenBowerSettings(server_url="https://openbower.example.com", api_key="obw_secret")


class OpenBowerCheckTests(SimpleTestCase):
    def _check(self, answer: httpx.Response | Exception) -> tuple[ConnectionCheckResponse, mock.MagicMock]:
        with (
            mock.patch("integrations.openbower.services.client.outbound_block_reason", return_value=None),
            mock.patch("integrations.openbower.services.client.guarded_request", side_effect=[answer]) as get,
        ):
            return OpenBowerCheckOperation(SETTINGS).run(), get

    def test_a_working_key_is_ok_and_reads_one_row_with_it(self) -> None:
        result, get = self._check(httpx.Response(200, json={"items": []}))
        self.assertTrue(result.ok)
        self.assertEqual(get.call_args.args[:2], ("GET", "https://openbower.example.com/v1/sheets?kind=log&limit=1"))
        self.assertEqual(get.call_args.kwargs["headers"], {"Authorization": "Bearer obw_secret"})

    def test_each_answer_is_said_under_its_field(self) -> None:
        cases = [
            # Something answered, but not OpenBower's API: the key was never tried.
            (httpx.Response(200, text="<html>home</html>"), "server_url", "not as OpenBower's API"),
            (httpx.Response(200, json={"detail": "ok"}), "server_url", "not as OpenBower's API"),
            (httpx.Response(401), "api_key", KEY_REFUSED),
            (httpx.Response(403), "api_key", KEY_REFUSED),
            (httpx.Response(404), "server_url", "has no OpenBower API"),
            (httpx.Response(503), "server_url", "answered 503"),
            (httpx.ConnectError("refused"), "server_url", "host.docker.internal"),
            # Where the name resolved at connect time is blocked (the pinned transport).
            (SsrfBlocked("10.0.0.1"), "server_url", "resolves to a blocked address"),
            # One the HTTP client won't call: said, not a 500.
            (httpx.InvalidURL("bad host"), "server_url", "isn't an address this server can call"),
            # An address the HTTP client won't call (a row saved before the rule): said, not a 500.
            (httpx.InvalidURL("Invalid non-printable ASCII character in URL"), "server_url", "isn't an address"),
        ]
        for answer, field, words in cases:
            with self.subTest(answer=answer):
                result, _get = self._check(answer)
                self.assertEqual((result.ok, result.field), (False, field))
                self.assertIn(words, result.error or "")
                self.assertNotIn("obw_secret", result.error or "")

    def test_a_redirect_says_where_it_points_and_isnt_followed(self) -> None:
        moved = "https://www.openbower.example.com/v1/sheets?kind=log&limit=1"
        cases = [
            # The API moved (http to https, a www host): use the new address.
            (moved, "redirects to https://www.openbower.example.com. Use that address instead."),
            # Somewhere that isn't the API (a web app's sign-in), resolved from a relative path.
            ("/login?next=/v1/sheets", "redirects to https://openbower.example.com/login?next=/v1/sheets, not to"),
            # No Location at all.
            (None, "didn't say where. Check the address."),
        ]
        for location, words in cases:
            with self.subTest(location=location):
                headers = {"location": location} if location else {}
                result, get = self._check(httpx.Response(301, headers=headers))
                self.assertEqual((result.ok, result.field), (False, "server_url"))
                self.assertIn(words, result.error or "")
                self.assertNotIn("Try again", result.error or "")
                self.assertEqual(get.call_count, 1)

    def test_a_blocked_address_is_refused_before_any_call(self) -> None:
        with (
            mock.patch(
                "integrations.openbower.services.client.outbound_block_reason", return_value="a private address"
            ),
            mock.patch("integrations.openbower.services.client.guarded_request") as get,
        ):
            result = OpenBowerCheckOperation(SETTINGS).run()
        self.assertEqual((result.ok, result.field), (False, "server_url"))
        get.assert_not_called()
