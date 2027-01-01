"""The LLM connection's check: a keyed `GET <address>/models` (every page), its models
when it answers a model list (refused under the default model when that
isn't one of them), and what's wrong under the setting it's about when not."""

from typing import Any
from unittest import mock

import httpx
from django.test import SimpleTestCase, override_settings
from pydantic import ValidationError

from common.safe_http import ResponseOutOfBounds
from integrations.openai_compat.operations.check import MODELS_MAX, OpenAICompatCheckOperation
from integrations.openai_compat.words import unreachable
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
        # FAILS (Anthropic's 400) if the version header isn't sent.
        self.assertEqual(
            request.call_args.kwargs["headers"], {"anthropic-version": "2023-06-01", "Authorization": "Bearer sk-test"}
        )
        self.assertEqual(request.call_args.kwargs["params"], {"limit": 1000})

    def test_an_oversized_answer_says_so_not_unreachable(self) -> None:
        result, _ = _check(ResponseOutOfBounds("too big"))
        self.assertEqual((result.ok, result.field), (False, "base_url"))
        self.assertIn("more than 1 MB", result.error or "")

    def test_the_models_listed_are_capped(self) -> None:
        many = [f"m{n:04d}" for n in range(MODELS_MAX + 20)]
        result, _ = _check(_models(*many), model="m0000")
        self.assertEqual((result.ok, len(result.models)), (True, MODELS_MAX))

    def test_no_key_sends_no_key(self) -> None:
        _result, request = _check(_models("m1"))
        self.assertEqual(request.call_args.kwargs["headers"], {"anthropic-version": "2023-06-01"})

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

    def test_a_refusal_says_its_own_words_and_only_a_passing_one_says_try_again(self) -> None:
        anthropic = httpx.Response(
            400, json={"type": "error", "error": {"type": "invalid_request_error", "message": "a header is required"}}
        )
        said, _ = _check(anthropic)
        bare, _ = _check(httpx.Response(400))
        # FAILS ("Try again in a moment") if a request the server won't take is said as passing.
        self.assertEqual(
            said.error, f"The LLM at {SERVER} answered 400: a header is required. Check the connection's settings."
        )
        self.assertEqual(bare.error, f"The LLM at {SERVER} answered 400. Check the connection's address and key.")
        self.assertEqual((said.field, said.answered), ("base_url", True))
        for status in (429, 503):
            with self.subTest(status):
                result, _ = _check(httpx.Response(status))
                self.assertIn("Try again in a moment", result.error or "")
        long, _ = _check(httpx.Response(422, json={"error": {"message": "x" * 500}}))
        self.assertLess(len(long.error or ""), 400)

    def test_a_list_that_pages_is_read_to_the_end(self) -> None:
        llm = OpenAICompatSettings(base_url=SERVER, api_key="sk-test", default_model="m3")
        pages = [
            httpx.Response(200, json={"data": [{"id": "m1"}, {"id": "m2"}], "has_more": True, "last_id": "m2"}),
            httpx.Response(200, json={"data": [{"id": "m3"}], "has_more": False, "last_id": "m3"}),
        ]
        with mock.patch(REQUEST, side_effect=pages) as request:
            result = OpenAICompatCheckOperation(llm).run()
        # FAILS (m3 refused as not served) if only the first page is read.
        self.assertEqual((result.ok, result.models), (True, ["m1", "m2", "m3"]))
        self.assertEqual(request.call_args.kwargs["params"], {"limit": 1000, "after_id": "m2"})

    def test_a_list_cut_short_doesnt_refuse_the_default_model(self) -> None:
        llm = OpenAICompatSettings(base_url=SERVER, api_key="sk-test", default_model="elsewhere")
        page = {"data": [{"id": "m1"}], "has_more": True, "last_id": "m1"}
        with mock.patch(REQUEST, side_effect=lambda *a, **k: httpx.Response(200, json=page)) as request:
            result = OpenAICompatCheckOperation(llm).run()
        # FAILS (refused as not served) if a list with more past the cap reads as complete.
        self.assertTrue(result.ok)
        self.assertEqual(request.call_count, 5)

    @override_settings(LLM_LOCALHOST_ALIAS="host.docker.internal")
    def test_an_address_on_localhost_is_asked_at_the_alias_and_named_as_typed(self) -> None:
        llm = OpenAICompatSettings(base_url="http://localhost:11434/v1", default_model="m1")
        with mock.patch(REQUEST, side_effect=httpx.ConnectError("refused")) as request:
            result = OpenAICompatCheckOperation(llm).run()
        # FAILS (localhost asked inside the container) if the check calls the address as typed.
        self.assertEqual(request.call_args.args, ("GET", "http://host.docker.internal:11434/v1/models"))
        self.assertIn("Can't reach an LLM at http://localhost:11434/v1.", result.error or "")
        self.assertNotIn("host.docker.internal", result.error or "")

    @override_settings(LLM_LOCALHOST_ALIAS="host.docker.internal", LLM_BLOCK_PRIVATE_IPS=True)
    def test_the_outbound_rule_judges_the_address_as_typed(self) -> None:
        llm = OpenAICompatSettings(base_url="http://127.0.0.1:11434/v1", default_model="m1")
        with mock.patch(REQUEST) as request:
            result = OpenAICompatCheckOperation(llm).run()
        # FAILS (asked, then "resolves to a blocked address") if the rule judges the alias instead.
        request.assert_not_called()
        self.assertIn("127.0.0.1", result.error or "")


class UnreachableWordsTests(SimpleTestCase):
    def test_an_address_on_localhost_says_what_usually_stops_it(self) -> None:
        local, other = "http://localhost:11434/v1", "https://llm.example.com/v1"
        # FAILS (circular advice, or a Docker note for a hosted LLM) if the words don't follow the address.
        self.assertIn(
            "on Linux it has to listen beyond 127.0.0.1", unreachable(local, "http://host.docker.internal:11434/v1")
        )
        self.assertIn("if OpenMagpie runs in Docker", unreachable(local, local))
        self.assertEqual(
            unreachable(other, other),
            f"Can't reach an LLM at {other}. Check the address is how this server reaches it.",
        )


NEARBY = "integrations.openai_compat.operations.check.answers_at"


class NearbyCheckTests(SimpleTestCase):
    def _run(self, response: httpx.Response | Exception, *, nearby: bool = True, key: str = ""):
        llm = OpenAICompatSettings(base_url="http://192.168.0.10/v1", api_key=key, default_model="m1")
        effect: dict[str, Any] = (
            {"side_effect": response} if isinstance(response, Exception) else {"return_value": response}
        )
        with (
            mock.patch(REQUEST, **effect),
            mock.patch(NEARBY, return_value="http://192.168.0.10:11434/v1") as tried,
        ):
            check = OpenAICompatCheckOperation(llm)
            answer = check.run()
            return (check.suggest_fix(answer) if nearby else answer), tried

    def test_an_address_another_could_fix_says_where_one_answers(self) -> None:
        for name, response in {
            "can't connect": httpx.ConnectError("refused"),
            "no API there": httpx.Response(404),
            "not the API": httpx.Response(200, text="<html></html>"),
            "an https port asked over http": httpx.Response(400, text="plain HTTP request sent to HTTPS port"),
        }.items():
            with self.subTest(name):
                result, tried = self._run(response)
                # FAILS (the fix never offered) if this failure doesn't try nearby addresses.
                self.assertEqual(result.answers_at, "http://192.168.0.10:11434/v1")
                self.assertFalse(result.ok)
                tried.assert_called_once()

    def test_a_failure_the_address_doesnt_cause_tries_nothing(self) -> None:
        for name, response in {
            "a key refusal": httpx.Response(401),
            "a server error": httpx.Response(503),
            "too many requests": httpx.Response(429),
            "a refusal in its own words": httpx.Response(400, json={"error": {"message": "bad model"}}),
            "a bare refusal other than 400": httpx.Response(405),
            "it works": _models("m1"),
        }.items():
            with self.subTest(name):
                result, tried = self._run(response, key="k")
                # FAILS (a right address second-guessed) if these try other addresses.
                self.assertIsNone(result.answers_at)
                tried.assert_not_called()

    def test_a_check_alone_never_tries_nearby_addresses(self) -> None:
        result, tried = self._run(httpx.ConnectError("refused"), nearby=False)
        # FAILS (Check now, a save, the background pass probing ports) if `run` looks nearby itself.
        self.assertIsNone(result.answers_at)
        tried.assert_not_called()
