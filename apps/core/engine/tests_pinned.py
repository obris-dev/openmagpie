"""With private addresses blocked (`LLM_BLOCK_PRIVATE_IPS`), the engine's
own calls (judging, extracting, the status probe) can't reach one through a
name: each connection resolves once, refuses a blocked address, and
connects to the address it checked. Off, a local LLM answers."""

import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

from django.test import SimpleTestCase

from engine.engines import OpenAICompatEngine
from engine.engines.base import EngineRequestRejected
from sources.connectors.hackernews.payloads import HackerNewsFeedPayload

HOST = "llm.test"


class _Models(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        body = json.dumps({"object": "list", "data": [{"id": "m1", "object": "model"}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        pass


class PinnedEngineTests(SimpleTestCase):
    def setUp(self) -> None:
        self.server = HTTPServer(("127.0.0.1", 0), _Models)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        port = self.server.server_address[1]
        real = socket.getaddrinfo

        def resolve(host, *args, **kwargs):  # llm.test is the private server; the rest as usual
            return real("127.0.0.1" if host == HOST else host, *args, **kwargs)

        patcher = mock.patch("socket.getaddrinfo", side_effect=resolve)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.base_url = f"http://{HOST}:{port}/v1"

    def _status(self, *, block_private_ips: bool):
        engine = OpenAICompatEngine(base_url=self.base_url, default_model="m1", block_private_ips=block_private_ips)
        return engine.status()

    def test_a_name_resolving_privately_is_refused_when_private_addresses_are_blocked(self) -> None:
        status = self._status(block_private_ips=True)
        # FAILS (the private server answers) if the engine's client isn't pinned.
        self.assertFalse(status.available)
        self.assertEqual(status.available_models, [])
        self.assertIn("its address is a private one", status.unreachable_reason)

    def test_a_judgment_refused_that_way_is_permanent_saying_why(self) -> None:
        engine = OpenAICompatEngine(base_url=self.base_url, default_model="m1", block_private_ips=True)
        with self.assertRaises(EngineRequestRejected) as caught:
            engine.judge(HackerNewsFeedPayload.sample(), instructions="anything about LLMs")
        self.assertIn("its address is a private one", str(caught.exception))

    def test_off_a_local_llm_answers(self) -> None:
        status = self._status(block_private_ips=False)
        self.assertTrue(status.available, status.unreachable_reason)
        self.assertEqual(status.available_models, ["m1"])
