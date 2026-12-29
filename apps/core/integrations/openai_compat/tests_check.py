"""The LLM connection's check: one keyed `GET <address>/models`, its models
when it answers a model list (refused under the default model when that
isn't one of them), and what's wrong under the setting it's about when not."""

from typing import Any
from unittest import mock

import httpx
from django.test import SimpleTestCase
from pydantic import ValidationError

from common.safe_http import ResponseOutOfBounds
from integrations.openai_compat.operations.check import MODELS_MAX, OpenAICompatCheckOperation
from openmagpie_schema.connections import FOR_CHECK, OpenAICompatSettings

SERVER = "http://ollama.test:11434/v1"
REQUEST = "integrations.openai_compat.operations.check.guarded_request"


def _check(response: httpx.Response | Exception, *, key: str = "", model: str = "m1"):
    llm = OpenAICompatSettings(base_url=SERVER, api_key=key, default_model=model)
    effect: dict[str, Any] = (
        {"side_effect": response} if isinstance(response, Exception) else {"return_value": response}
    )
    with mock.patch(REQUEST, **effect) as request:
        return OpenAICompatCheckOperation(llm).run(), request


def _models(*ids: str) -> httpx.Response:
    return httpx.Response(200, json={"object": "list", "data": [{"id": model, "object": "model"} for model in ids]})


class OpenAICompatCheckTests(SimpleTestCase):
    def test_a_model_list_is_ok_with_its_models(self) -> None:
        result, request = _check(_models("m2", "m1"), key="sk-test")
        self.assertEqual((result.ok, result.models), (True, ["m1", "m2"]))
        self.assertEqual(request.call_args.args, ("GET", f"{SERVER}/models"))
        self.assertEqual(request.call_args.kwargs["headers"], {"Authorization": "Bearer sk-test"})

    def test_an_oversized_answer_says_so_not_unreachable(self) -> None:
        result, _ = _check(ResponseOutOfBounds("too big"))
        self.assertEqual((result.ok, result.field), (False, "base_url"))
        self.assertIn("more than 1 MB", result.error or "")

    def test_the_models_listed_are_capped(self) -> None:
        many = [f"m{n:04d}" for n in range(MODELS_MAX + 20)]
        result, _ = _check(_models(*many), model="m0000")
        self.assertEqual((result.ok, len(result.models)), (True, MODELS_MAX))

    def test_no_key_sends_no_header(self) -> None:
        _result, request = _check(_models("m1"))
        self.assertEqual(request.call_args.kwargs["headers"], {})

    def test_a_default_model_it_doesnt_serve_is_refused_with_its_models(self) -> None:
        result, _ = _check(_models("m2"), model="m1")
        self.assertEqual((result.ok, result.field, result.models), (False, "default_model", ["m2"]))
        self.assertIn("doesn't serve m1", result.error or "")

    def test_a_check_with_no_default_model_yet_lists_the_models(self) -> None:
        llm = OpenAICompatSettings.model_validate({"base_url": SERVER, "default_model": ""}, context=FOR_CHECK)
        with mock.patch(REQUEST, return_value=_models("m2", "m1")):
            result = OpenAICompatCheckOperation(llm).run()
        self.assertEqual((result.ok, result.field, result.models), (True, None, ["m1", "m2"]))
        # A save still needs one.
        with self.assertRaises(ValidationError):
            OpenAICompatSettings(base_url=SERVER, default_model="")

    def test_a_model_named_without_its_tag_is_its_latest_as_ollama_runs_it(self) -> None:
        self.assertTrue(_check(_models("llama3:latest"), model="llama3")[0].ok)
        # Only :latest: another tag, or a tagged name the list lacks, is still refused.
        self.assertFalse(_check(_models("llama3:8b"), model="llama3")[0].ok)
        self.assertFalse(_check(_models("llama3:latest"), model="llama3:8b")[0].ok)

    def test_what_isnt_a_model_list_is_said_under_the_address(self) -> None:
        result, _ = _check(httpx.Response(200, text="<html>"))
        self.assertEqual((result.ok, result.field), (False, "base_url"))
        self.assertIn("not as an OpenAI-compatible API", result.error or "")

    def test_a_refused_key_or_a_missing_one_is_said_under_the_key(self) -> None:
        refused, _ = _check(httpx.Response(401), key="sk-bad")
        needed, _ = _check(httpx.Response(401))
        self.assertEqual((refused.field, needed.field), ("api_key", "api_key"))
        # FAILS (False: stored as can't be reached) if a refusal from the server isn't an answer.
        self.assertEqual((refused.answered, needed.answered), (True, True))
        self.assertIn("didn't accept this key", refused.error or "")
        self.assertIn("needs an API key", needed.error or "")

    def test_what_counts_as_the_server_answering(self) -> None:
        # FAILS (a run that works re-queued every minute) if an answer from the
        # server is kept as unreachable, or (a dead LLM behind a gateway shown
        # available) if a server error counts as one.
        cases = {
            "too big": (ResponseOutOfBounds("too big"), True),
            "slow": (httpx.ReadTimeout("slow"), True),
            "never connected": (httpx.ConnectTimeout("no route"), False),
            "a gateway's 503": (httpx.Response(503), False),
            "a 429": (httpx.Response(429), True),
        }
        for name, (response, answered) in cases.items():
            with self.subTest(name):
                result, _ = _check(response)
                self.assertEqual((result.ok, result.answered), (False, answered))

    def test_no_api_and_no_answer_are_said_under_the_address(self) -> None:
        missing, _ = _check(httpx.Response(404))
        unreachable, _ = _check(httpx.ConnectError("refused"))
        self.assertIn("has no OpenAI-compatible API", missing.error or "")
        self.assertIn("Can't reach an LLM", unreachable.error or "")
        self.assertEqual((missing.field, unreachable.field), ("base_url", "base_url"))
        self.assertEqual((missing.answered, unreachable.answered), (True, False))
