"""_PinnedBackend: resolve the host once, validate the IP, and connect to that
pinned IP (so httpx can't re-resolve); and `guarded_request` reading an
answer within its byte cap and time budget. Unit-tested without network by mocking
getaddrinfo + the parent connect_tcp; TLS-against-the-hostname-while-connected-
to-the-IP was verified separately against a real HTTPS host."""

from __future__ import annotations

import gzip
from unittest import mock

import httpx
from django.test import SimpleTestCase, override_settings
from httpcore._backends.sync import SyncBackend

from common.outbound_policy import WEBHOOK_POLICY
from common.safe_http import (
    GUARDED_MAX_BYTES,
    ResponseOutOfBounds,
    SsrfBlocked,
    _PinnedBackend,
    guarded_request,
    pinned_transport,
)

_MOD = "common.safe_http"


class PinnedBackendTests(SimpleTestCase):
    def test_blocks_a_host_that_resolves_to_a_private_ip(self) -> None:
        # The rebinding case: the single resolution returns a private IP -> refuse.
        with (
            mock.patch(f"{_MOD}.socket.getaddrinfo", return_value=[(2, 1, 6, "", ("10.0.0.5", 80))]),
            self.assertRaises(SsrfBlocked),
        ):
            _PinnedBackend().connect_tcp("rebind.evil.test", 80)

    def test_blocks_a_private_ip_literal(self) -> None:
        with self.assertRaises(SsrfBlocked):
            _PinnedBackend().connect_tcp("169.254.169.254", 80)  # link-local (cloud metadata)

    def test_pinned_transport_installs_the_backend(self) -> None:
        # Tripwire on the private httpcore wiring: if a future httpcore moves
        # `_pool` / `_network_backend`, this fails loudly instead of the pin
        # silently no-op'ing (apps/core also bounds httpcore to 1.x).
        backend = getattr(pinned_transport()._pool, "_network_backend", None)
        self.assertIsInstance(backend, _PinnedBackend)

    def test_connects_to_the_resolved_ip_not_the_hostname(self) -> None:
        # The pin: we connect to the validated IP, not the name (no re-resolution).
        with (
            mock.patch(f"{_MOD}.socket.getaddrinfo", return_value=[(2, 1, 6, "", ("93.184.216.34", 80))]),
            mock.patch.object(SyncBackend, "connect_tcp", return_value="STREAM") as parent,
        ):
            out = _PinnedBackend().connect_tcp("example.com", 80)
        self.assertEqual(out, "STREAM")
        self.assertEqual(parent.call_args.args[0], "93.184.216.34")


def _answer(chunks: list[bytes], **headers: str) -> httpx.MockTransport:
    return httpx.MockTransport(lambda request: httpx.Response(200, headers=headers, content=iter(chunks)))


@override_settings(WEBHOOK_BLOCK_PRIVATE_IPS=True)
class GuardedRequestTests(SimpleTestCase):
    """The answer to a user-supplied address is read within bounds: a flood or
    a drip is an `httpx.HTTPError` (as an unreachable service is), never a
    worker held."""

    def _call(self, transport: httpx.MockTransport) -> httpx.Response:
        with mock.patch(f"{_MOD}.pinned_transport", return_value=transport):
            return guarded_request("GET", "https://openbower.example.com/v1/sheets", timeout=5, policy=WEBHOOK_POLICY)

    def test_a_small_answer_reads_as_sent_decoded(self) -> None:
        response = self._call(_answer([gzip.compress(b'{"items": []}')], **{"content-encoding": "gzip"}))
        self.assertEqual((response.status_code, response.json()), (200, {"items": []}))

    def test_an_answer_over_the_cap_is_refused_mid_stream(self) -> None:
        chunks = [b"x" * 65536] * (GUARDED_MAX_BYTES // 65536 + 2)
        # FAILS (the whole body read, however big) if the answer isn't capped.
        with self.assertRaises(ResponseOutOfBounds):
            self._call(_answer(chunks))
        self.assertTrue(issubclass(ResponseOutOfBounds, httpx.HTTPError))

    def test_an_answer_still_arriving_past_the_budget_is_refused(self) -> None:
        # Each chunk within the per-read timeout, the whole past twice it.
        clock = iter([0.0, 4.0, 8.0, 12.0])
        with (
            mock.patch(f"{_MOD}.time.monotonic", side_effect=lambda: next(clock)),
            self.assertRaises(ResponseOutOfBounds),
        ):
            self._call(_answer([b"a", b"b", b"c"]))
