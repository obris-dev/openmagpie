"""The addresses near one an LLM didn't answer at, and which of them answers
as an OpenAI-compatible API (no key sent, through the outbound policy)."""

from collections.abc import Callable
from unittest import mock

import httpx
from django.test import SimpleTestCase, override_settings

from integrations.openai_compat.operations.nearby import answers_at, nearby_addresses

REQUEST = "integrations.openai_compat.operations.nearby.guarded_request"
MODELS = httpx.Response(200, json={"data": [{"id": "m1"}]})
NEEDS_KEY = httpx.Response(401, json={"error": {"message": "Missing bearer authentication"}})


def _serving(answers: dict[str, httpx.Response]) -> Callable[..., httpx.Response]:
    """A fake network: `answers` by `/models` URL, every other address refused."""

    def request(_method: str, url: str, **_kwargs: object) -> httpx.Response:
        if url in answers:
            return answers[url]
        raise httpx.ConnectError("refused")

    return request


class NearbyAddressesTests(SimpleTestCase):
    def test_each_usual_mistake_has_its_fix_first(self) -> None:
        # FAILS (the fix offered isn't the one a person made) if a mistake's fix isn't first in line.
        cases = {
            "http://192.168.0.10:11434": "http://192.168.0.10:11434/v1",
            "http://192.168.0.10:11434/": "http://192.168.0.10:11434/v1",
            "http://localhost:11434/api": "http://localhost:11434/v1",
            "http://localhost:1234/v1/models": "http://localhost:1234/v1",
            "http://localhost:8000/v1/chat/completions": "http://localhost:8000/v1",
            "https://localhost:11434/v1": "http://localhost:11434/v1",
        }
        for typed, first in cases.items():
            with self.subTest(typed):
                self.assertEqual(nearby_addresses(typed)[0], first)

    def test_a_local_host_with_no_port_tries_the_usual_ports(self) -> None:
        tried = nearby_addresses("http://192.168.0.10/v1")
        # FAILS (a missing port is never found) if the usual servers' ports aren't tried.
        self.assertEqual(
            tried,
            [
                "https://192.168.0.10/v1",
                "http://192.168.0.10:11434/v1",
                "http://192.168.0.10:1234/v1",
                "http://192.168.0.10:8000/v1",
                "http://192.168.0.10:8080/v1",
                "http://192.168.0.10:4000/v1",
                "http://192.168.0.10:1337/v1",
                "http://192.168.0.10:5001/v1",
            ],
        )
        for host in ("localhost", "ollama", "gpu-box.local", "[::1]", "10.0.0.5"):
            with self.subTest(host):
                self.assertIn(f"http://{host}:11434/v1", nearby_addresses(f"http://{host}/v1"))

    def test_a_public_host_or_a_typed_port_tries_no_ports(self) -> None:
        # FAILS (a port scan of someone else's host, or the port typed overridden) if ports are tried here.
        self.assertEqual(nearby_addresses("https://llm.example.com/v1"), ["http://llm.example.com/v1"])
        self.assertEqual(nearby_addresses("http://192.168.0.10:9000/v1"), ["https://192.168.0.10:9000/v1"])
        self.assertEqual(nearby_addresses("http://8.8.8.8/v1"), ["https://8.8.8.8/v1"])


class AnswersAtTests(SimpleTestCase):
    def test_the_first_in_order_that_answers_wins(self) -> None:
        answers = {
            "http://192.168.0.10:1234/v1/models": MODELS,
            "http://192.168.0.10:11434/v1/models": MODELS,
        }
        with mock.patch(REQUEST, side_effect=_serving(answers)):
            found = answers_at(nearby_addresses("http://192.168.0.10/v1"))
        # FAILS (the offer depends on which reply came back first) if order doesn't decide.
        self.assertEqual(found, "http://192.168.0.10:11434/v1")

    def test_only_a_model_list_or_a_key_refusal_is_an_answer(self) -> None:
        cases = {
            "a model list": (MODELS, True),
            "an OpenAI-shaped key refusal": (NEEDS_KEY, True),
            "a web page": (httpx.Response(200, text="<html>router</html>"), False),
            "other JSON": (httpx.Response(200, json={"status": "ok"}), False),
            "a bare 401": (httpx.Response(401, text="Unauthorized"), False),
            "a redirect": (httpx.Response(302, headers={"location": "/login"}), False),
        }
        for name, (response, answers) in cases.items():
            with self.subTest(name), mock.patch(REQUEST, return_value=response):
                # FAILS (a router's admin page offered as an LLM) if any reply counts.
                self.assertEqual(answers_at(["http://192.168.0.10:8000/v1"]) is not None, answers)

    def test_no_key_is_sent(self) -> None:
        with mock.patch(REQUEST, return_value=MODELS) as request:
            answers_at(["http://192.168.0.10:11434/v1"])
        # FAILS (a key sent in the clear to an address nobody typed) if a try carries one.
        self.assertNotIn("Authorization", request.call_args.kwargs["headers"])

    @override_settings(LLM_BLOCK_PRIVATE_IPS=True)
    def test_an_address_the_outbound_rule_refuses_isnt_asked(self) -> None:
        with mock.patch(REQUEST, return_value=MODELS) as request:
            found = answers_at(["http://192.168.0.10:11434/v1"])
        # FAILS (the check reaches where this server may not) if a try skips the outbound rule.
        self.assertIsNone(found)
        request.assert_not_called()

    @override_settings(LLM_LOCALHOST_ALIAS="host.docker.internal")
    def test_localhost_is_asked_where_core_reaches_it_and_offered_as_typed(self) -> None:
        answers = {"http://host.docker.internal:11434/v1/models": MODELS}
        with mock.patch(REQUEST, side_effect=_serving(answers)):
            found = answers_at(nearby_addresses("http://localhost:11434"))
        # FAILS (localhost asked inside the container, or the alias offered) if tries ignore `reach`.
        self.assertEqual(found, "http://localhost:11434/v1")
