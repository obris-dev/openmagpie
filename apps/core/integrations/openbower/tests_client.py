"""`integrations.openbower.services.client`: every call checked against the outbound policy (no DNS
lookup) and pinned to the checked address when private addresses are
blocked, refused (named) when the pinned lookup lands on one or the HTTP
client won't call the address, never following a redirect; what each
status means; and only OpenBower's own refusal words relayed."""

from unittest import mock

import httpx
from django.test import SimpleTestCase, override_settings

from common import safe_http
from common.safe_http import SsrfBlocked
from integrations.openbower import exceptions
from integrations.openbower.services import client
from integrations.openbower.services.client import RELAYED_DETAIL_MAX_LENGTH, KeyAnswer, OpenBowerClient, _detail

URL = "https://api.example.io/v1/signals"
SERVER = "https://api.example.io"


class TransportTests(SimpleTestCase):
    def _transport_used(self) -> object:
        """The transport the call went through (`common.safe_http`'s guarded
        request); never a redirect."""
        with (
            mock.patch.object(safe_http, "pinned_transport", return_value="pinned"),
            mock.patch.object(safe_http.httpx, "Client") as http,
        ):
            client._get(URL)
        self.assertIs(http.call_args.kwargs["follow_redirects"], False)
        return http.call_args.kwargs["transport"]

    @override_settings(WEBHOOK_BLOCK_PRIVATE_IPS=True)
    def test_blocking_private_addresses_pins_the_checked_address(self) -> None:
        # FAILS if the call resolves the host again after the check.
        self.assertEqual(self._transport_used(), "pinned")

    @override_settings(WEBHOOK_BLOCK_PRIVATE_IPS=False)
    def test_allowing_private_addresses_needs_no_pin(self) -> None:
        # A local OpenBower is a private address; pinning would refuse it.
        self.assertIsNone(self._transport_used())

    @override_settings(WEBHOOK_BLOCK_PRIVATE_IPS=True)
    def test_a_pinned_lookup_landing_on_a_blocked_address_is_named(self) -> None:
        with (
            mock.patch.object(safe_http.httpx.Client, "stream", side_effect=SsrfBlocked("10.0.0.1")),
            self.assertRaises(exceptions.AddressBlocked),
        ):
            client._post(URL, json={})


class PolicyTests(SimpleTestCase):
    def test_an_address_the_policy_refuses_never_goes_out_and_is_looked_up_by_no_one(self) -> None:
        with (
            mock.patch.object(client, "outbound_block_reason", return_value="a private address") as why,
            mock.patch.object(client, "guarded_request") as sent,
            self.assertRaises(exceptions.AddressBlocked) as raised,
        ):
            OpenBowerClient(server_url=SERVER, api_key="k").create_signal(label="x", columns=[])
        # FAILS (a call made, or a resolver's hiccup read as a refusal) if the check is skipped or resolves.
        sent.assert_not_called()
        self.assertEqual(str(raised.exception), "a private address")
        self.assertIs(why.call_args.kwargs["resolve_dns"], False)

    def test_an_address_the_http_client_wont_call_is_named_not_a_500(self) -> None:
        calls = {
            "create": lambda: OpenBowerClient(server_url=SERVER, api_key="k").create_signal(label="x", columns=[]),
            "read": lambda: OpenBowerClient.Global.read_columns(URL),
            "check": lambda: OpenBowerClient(server_url=SERVER, api_key="k").check_key(),
        }
        for name, call in calls.items():
            with (
                self.subTest(name),
                mock.patch.object(client, "outbound_block_reason", return_value=None),
                mock.patch.object(client, "guarded_request", side_effect=httpx.InvalidURL("bad host")),
                # FAILS (httpx.InvalidURL escapes: a 500) if the send path doesn't map it.
                self.assertRaises(exceptions.InvalidAddress) as raised,
            ):
                call()
            self.assertNotIn("bad host", str(raised.exception))


class AnswerTests(SimpleTestCase):
    def _with(self, response: httpx.Response):
        return mock.patch.object(client, "_get", return_value=response)

    def test_the_key_checks_answers(self) -> None:
        cases = [
            (httpx.Response(200, json={"items": []}), KeyAnswer.WORKS),
            (httpx.Response(200, text="<html>"), KeyAnswer.NOT_THE_API),
            (httpx.Response(401), KeyAnswer.KEY_REFUSED),
            (httpx.Response(403), KeyAnswer.KEY_REFUSED),
            (httpx.Response(404), KeyAnswer.NO_API),
            (httpx.Response(302, headers={"location": "https://www.api.example.io/v1/sheets"}), KeyAnswer.MOVED),
            (httpx.Response(302, headers={"location": "/login"}), KeyAnswer.REDIRECTS),
            (httpx.Response(302), KeyAnswer.REDIRECTS_NOWHERE),
            (httpx.Response(500), KeyAnswer.OTHER),
        ]
        for response, answer in cases:
            with self.subTest(status=response.status_code, answer=answer), self._with(response):
                self.assertEqual(OpenBowerClient(server_url=SERVER, api_key="k").check_key().answer, answer)

    def test_a_signal_read_says_gone_for_a_url_that_no_longer_works(self) -> None:
        for status, gone in ((401, True), (404, True), (400, False)):
            with self.subTest(status=status), self._with(httpx.Response(status)):
                with self.assertRaises(exceptions.Refused) as raised:
                    OpenBowerClient.Global.read_columns(URL)
                self.assertEqual(raised.exception.gone, gone)

    def test_a_signal_read_is_bounded_well_inside_what_a_client_waits(self) -> None:
        answer = httpx.Response(200, json={"columns": []})
        with self._with(answer) as get:
            OpenBowerClient.Global.read_columns(URL)
        # FAILS (a slow OpenBower saving after the web gave up at 10s) at the delivery timeout.
        timeout = get.call_args.kwargs["timeout"]
        self.assertEqual(timeout, client.READ_COLUMNS_TIMEOUT_SECONDS)
        self.assertLess(2 * timeout, 10)

    def test_an_outage_is_unreachable_with_its_status(self) -> None:
        with self._with(httpx.Response(503)), self.assertRaises(exceptions.Unreachable) as raised:
            OpenBowerClient.Global.read_columns(URL)
        self.assertEqual(raised.exception.status, 503)


class RelayedDetailTests(SimpleTestCase):
    def _response(self, body: object) -> httpx.Response:
        return httpx.Response(400, json=body, request=httpx.Request("POST", URL))

    def test_only_openbower_s_own_words_are_relayed(self) -> None:
        # FAILS if any other body is echoed back to the caller.
        self.assertEqual(_detail(self._response({"internal": "value"})), "Bad Request")
        self.assertEqual(_detail(self._response({"detail": "Invalid API key."})), "Invalid API key.")

    def test_a_long_detail_is_cut(self) -> None:
        relayed = _detail(self._response({"detail": "x" * (RELAYED_DETAIL_MAX_LENGTH + 10)}))
        self.assertEqual(len(relayed), RELAYED_DETAIL_MAX_LENGTH)
