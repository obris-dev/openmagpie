"""With private addresses blocked (`LLM_BLOCK_PRIVATE_IPS`), the engine's
own calls (judging, extracting) can't reach one through a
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


class _Judge(BaseHTTPRequestHandler):
    """A local LLM that judges everything on topic."""

    def do_POST(self) -> None:
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        verdict = json.dumps({"score": 0.9, "reason": "on topic"})
        body = json.dumps(
            {
                "id": "c1",
                "object": "chat.completion",
                "created": 0,
                "model": "m1",
                "choices": [
                    {"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": verdict}}
                ],
            }
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        pass


class PinnedEngineTests(SimpleTestCase):
    def setUp(self) -> None:
        self.server = HTTPServer(("127.0.0.1", 0), _Judge)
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

    def _engine(self, *, block_private_ips: bool) -> OpenAICompatEngine:
        return OpenAICompatEngine(base_url=self.base_url, default_model="m1", block_private_ips=block_private_ips)

    def test_a_judgment_refused_that_way_is_permanent_saying_why(self) -> None:
        engine = OpenAICompatEngine(base_url=self.base_url, default_model="m1", block_private_ips=True)
        with self.assertRaises(EngineRequestRejected) as caught:
            engine.judge(HackerNewsFeedPayload.sample(), instructions="anything about LLMs")
        self.assertIn("it resolves to a blocked address", str(caught.exception))
        # FAILS (None) if a run refused that way doesn't say so in the check's words.
        self.assertIn("a blocked address", engine.unreachable_reason(caught.exception) or "")

    def test_off_a_local_llm_answers(self) -> None:
        judged = self._engine(block_private_ips=False).judge(HackerNewsFeedPayload.sample(), instructions="LLMs")
        self.assertEqual(judged.score, 0.9)
