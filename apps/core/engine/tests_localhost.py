"""A run, and the install's probe, on an LLM whose address is on localhost,
with this server reaching its own machine by another name: called there,
named as typed."""

import os
from unittest import mock

import httpx
from django.test import SimpleTestCase
from openai import NotFoundError

from engine.engines import EngineRequestRejected, OpenAICompatEngine
from engine.scripts import probe
from engine.tests import PAYLOAD, _api_error, _client, _conn_error, _patch_client

TYPED = "http://localhost:11434/v1"
ALIAS = "host.docker.internal"


def _engine() -> OpenAICompatEngine:
    return OpenAICompatEngine(base_url=TYPED, default_model="m", localhost_alias=ALIAS)


class LocalhostRunTests(SimpleTestCase):
    def test_a_run_calls_the_alias(self) -> None:
        with _patch_client(_client()) as built:
            _engine()
        # FAILS (a run inside the container calls itself) if the client is given the address as typed.
        self.assertEqual(built.call_args.kwargs["base_url"], f"http://{ALIAS}:11434/v1")

    def test_a_run_names_the_address_as_typed(self) -> None:
        with _patch_client(_client(create_error=_api_error(NotFoundError, 404))):
            engine = _engine()
            with self.assertRaises(EngineRequestRejected) as rejected:
                engine.judge(PAYLOAD, instructions="x")
            unreachable = engine.unreachable_reason(_conn_error()) or ""
        # FAILS (the connection's report names an address nobody typed) if a run's words use the alias.
        for words in (str(rejected.exception), unreachable):
            with self.subTest(words):
                self.assertIn(TYPED, words)
                self.assertNotIn(ALIAS, words)
        self.assertIn("listen beyond 127.0.0.1", unreachable)


class LocalhostProbeTests(SimpleTestCase):
    def test_the_probe_calls_where_core_will_and_names_the_address_given(self) -> None:
        with (
            mock.patch.dict(os.environ, {"LLM_LOCALHOST_ALIAS": ALIAS}),
            mock.patch("engine.scripts.probe.httpx.get", side_effect=httpx.ConnectError("refused")) as get,
        ):
            _, reason = probe._classify(TYPED, "", 1.0)
        # FAILS (the install's probe checks its own container) if it calls the address as given.
        self.assertEqual(get.call_args.args, (f"http://{ALIAS}:11434/v1/models",))
        self.assertIn(TYPED, reason or "")
        self.assertNotIn(ALIAS, reason or "")
