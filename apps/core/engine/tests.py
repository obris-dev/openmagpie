"""Engine unit tests: the OpenAI-compatible engine (driven by a mocked `openai`
client), the standalone model probe, and the thin registry. No live LLM - the
engine's client is patched and the probe's httpx is stubbed."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from unittest import mock

import httpx
from django.test import SimpleTestCase
from openai import (
    APIConnectionError,
    APITimeoutError,
    AuthenticationError,
    BadRequestError,
    InternalServerError,
    NotFoundError,
    PermissionDeniedError,
    RateLimitError,
    UnprocessableEntityError,
)

from engine import checks, registry
from engine.engines import EngineRequestRejected, OpenAICompatEngine
from engine.scripts import probe
from openmagpie_schema.watch_actions import ExtractField
from sources.payloads import SourcePayload

ENGINE_MOD = "engine.engines.openai_compat.engine"

PAYLOAD = SourcePayload(
    external_id="e1",
    kind="rss_entry",
    occurred_at=datetime(2026, 1, 1, tzinfo=UTC),
    source="rss",
    title="A coach was hired",
    content="...body...",
)


def _engine(**kw) -> OpenAICompatEngine:
    return OpenAICompatEngine(base_url="http://llm.test/v1", default_model="m", **kw)


# ── openai client mocks ────────────────────────────────────────────────────
@contextmanager
def _patch_client(client: mock.MagicMock) -> Iterator[mock.MagicMock]:
    """Patch the engine module's `OpenAI` so the engine's eagerly-built
    `self._openai` is our mock; engines the registry built before or within
    it are dropped on both ends, so none built with the mock reaches another
    test (and none built before is reused here)."""
    registry.forget_built()
    try:
        with mock.patch(f"{ENGINE_MOD}.OpenAI", return_value=client) as patched:
            yield patched
    finally:
        registry.forget_built()


def _client(*, content: str | None = "{}", create_error=None) -> mock.MagicMock:
    """A mock `OpenAI` client. chat.completions.create returns a completion with
    `content` (or raises `create_error`). content=None -> empty choices."""
    c = mock.MagicMock()
    if create_error is not None:
        c.chat.completions.create.side_effect = create_error
    else:
        choices = [mock.MagicMock(message=mock.MagicMock(content=content))] if content is not None else []
        c.chat.completions.create.return_value = mock.MagicMock(choices=choices)
    return c


def _api_error(cls, status: int):
    """Build an openai APIStatusError subclass with the given HTTP status."""
    req = httpx.Request("POST", "http://llm.test/v1/chat/completions")
    return cls("boom", response=httpx.Response(status, request=req), body=None)


def _conn_error() -> APIConnectionError:
    return APIConnectionError(request=httpx.Request("GET", "http://llm.test/v1/models"))


class JudgeTests(SimpleTestCase):
    def test_parses_choices_content_into_judgment_result(self) -> None:
        with _patch_client(_client(content='{"score": 0.82, "reason": "on topic"}')):
            out = _engine().judge(PAYLOAD, instructions="coach hires")
        self.assertEqual(out.score, 0.82)
        self.assertEqual(out.reason, "on topic")
        self.assertEqual(out.model, "m")  # default_model used when no override

    def test_per_call_model_override_wins(self) -> None:
        with _patch_client(_client(content='{"score": 0.1, "reason": "no"}')):
            out = _engine().judge(PAYLOAD, instructions="x", model="llama3.1:70b")
        self.assertEqual(out.model, "llama3.1:70b")

    def test_empty_choices_fails_validation_transient(self) -> None:
        # No choices -> empty content -> JudgmentJSON validation error (recoverable
        # FAILED), NOT a permanent EngineRequestRejected.
        with _patch_client(_client(content=None)), self.assertRaises(Exception) as ctx:
            _engine().judge(PAYLOAD, instructions="x")
        self.assertNotIsInstance(ctx.exception, EngineRequestRejected)

    def test_judge_requests_strict_json_schema(self) -> None:
        c = _client(content='{"score": 1, "reason": "y"}')
        with _patch_client(c):
            _engine().judge(PAYLOAD, instructions="x")
        rf = c.chat.completions.create.call_args.kwargs["response_format"]
        self.assertEqual(rf["type"], "json_schema")
        self.assertTrue(rf["json_schema"]["strict"])

    def test_no_model_anywhere_is_permanent(self) -> None:
        # ENGINE_MODEL unset + no per-action pin -> permanent, before any HTTP call.
        eng = OpenAICompatEngine(base_url="http://llm.test/v1", default_model="")
        with self.assertRaises(EngineRequestRejected) as ctx:
            eng.judge(PAYLOAD, instructions="x")
        self.assertIn("default model", str(ctx.exception))


class JudgeErrorBucketTests(SimpleTestCase):
    """Permanent 4xx config defects (the SDK's typed exceptions) -> EngineRequestRejected;
    429/5xx/conn -> propagate as the SDK error (the drain maps it to recoverable FAILED)."""

    def _judge_raising(self, exc):
        with _patch_client(_client(create_error=exc)):
            _engine().judge(PAYLOAD, instructions="x")

    def test_401_is_permanent_auth_error(self) -> None:
        with self.assertRaises(EngineRequestRejected) as ctx:
            self._judge_raising(_api_error(AuthenticationError, 401))
        self.assertIn("API key", str(ctx.exception))

    def test_403_is_permanent_auth_error(self) -> None:
        with self.assertRaises(EngineRequestRejected):
            self._judge_raising(_api_error(PermissionDeniedError, 403))

    def test_404_points_at_url_and_model(self) -> None:
        with self.assertRaises(EngineRequestRejected) as ctx:
            self._judge_raising(_api_error(NotFoundError, 404))
        self.assertIn("address", str(ctx.exception))

    def test_400_is_permanent(self) -> None:
        with self.assertRaises(EngineRequestRejected):
            self._judge_raising(_api_error(BadRequestError, 400))

    def test_422_is_permanent(self) -> None:
        with self.assertRaises(EngineRequestRejected):
            self._judge_raising(_api_error(UnprocessableEntityError, 422))

    def test_429_is_transient_not_rejected(self) -> None:
        with self.assertRaises(RateLimitError):
            self._judge_raising(_api_error(RateLimitError, 429))

    def test_500_is_transient_not_rejected(self) -> None:
        with self.assertRaises(InternalServerError):
            self._judge_raising(_api_error(InternalServerError, 500))

    def test_connection_error_is_transient(self) -> None:
        with self.assertRaises(APIConnectionError):
            self._judge_raising(_conn_error())


class ExtractTests(SimpleTestCase):
    """The extract() hydration call: a dynamic strict schema built from the
    declared fields, and a reply coerced to exactly those keys (string-valued)."""

    FIELDS = [ExtractField(name="person", description="who"), ExtractField(name="org", description="where")]

    def test_parses_declared_fields(self) -> None:
        with _patch_client(_client(content='{"person": "Pat", "org": "Acme"}')):
            out = _engine().extract(PAYLOAD, fields=self.FIELDS)
        self.assertEqual(out.extracted, {"person": "Pat", "org": "Acme"})
        self.assertEqual(out.model, "m")  # default_model when no override

    def test_missing_field_coerced_to_empty(self) -> None:
        with _patch_client(_client(content='{"person": "Pat"}')):
            out = _engine().extract(PAYLOAD, fields=self.FIELDS)
        self.assertEqual(out.extracted, {"person": "Pat", "org": ""})

    def test_extra_keys_dropped_and_values_stringified(self) -> None:
        with _patch_client(_client(content='{"person": "Pat", "org": 5, "extra": "x"}')):
            out = _engine().extract(PAYLOAD, fields=self.FIELDS)
        self.assertEqual(out.extracted, {"person": "Pat", "org": "5"})  # only declared keys, all strings

    def test_non_string_scalars_serialized_as_json(self) -> None:
        # A non-strict backend returning a bool/number -> JSON repr ("true"/"5"),
        # not Python repr ("True"); consistent with the nested-dict/list branch.
        with _patch_client(_client(content='{"person": true, "org": 5}')):
            out = _engine().extract(PAYLOAD, fields=self.FIELDS)
        self.assertEqual(out.extracted, {"person": "true", "org": "5"})

    def test_non_object_reply_yields_all_empty(self) -> None:
        with _patch_client(_client(content='["nope"]')):
            out = _engine().extract(PAYLOAD, fields=self.FIELDS)
        self.assertEqual(out.extracted, {"person": "", "org": ""})

    def test_malformed_json_is_transient_not_permanent(self) -> None:
        # No choices -> empty content -> json.loads raises (recoverable FAILED),
        # NOT a permanent EngineRequestRejected (mirrors judge's backstop).
        with _patch_client(_client(content=None)), self.assertRaises(Exception) as ctx:
            _engine().extract(PAYLOAD, fields=self.FIELDS)
        self.assertNotIsInstance(ctx.exception, EngineRequestRejected)

    def test_builds_strict_schema_from_fields(self) -> None:
        c = _client(content='{"person": "p", "org": "o"}')
        with _patch_client(c):
            _engine().extract(PAYLOAD, fields=self.FIELDS)
        rf = c.chat.completions.create.call_args.kwargs["response_format"]
        self.assertEqual(rf["json_schema"]["name"], "extraction")
        self.assertTrue(rf["json_schema"]["strict"])
        schema = rf["json_schema"]["schema"]
        self.assertEqual(set(schema["properties"]), {"person", "org"})  # one property per declared field
        self.assertEqual(set(schema["required"]), {"person", "org"})  # all required (strict mode)
        self.assertFalse(schema["additionalProperties"])  # closed object

    def test_per_call_model_override_wins(self) -> None:
        with _patch_client(_client(content='{"person": "p", "org": "o"}')):
            out = _engine().extract(PAYLOAD, fields=self.FIELDS, model="big")
        self.assertEqual(out.model, "big")

    def test_no_model_anywhere_is_permanent(self) -> None:
        eng = OpenAICompatEngine(base_url="http://llm.test/v1", default_model="")
        with self.assertRaises(EngineRequestRejected):
            eng.extract(PAYLOAD, fields=self.FIELDS)


class UnreachableReasonTests(SimpleTestCase):
    def test_a_connection_error_is_unreachable_in_the_checks_words(self) -> None:
        reason = _engine().unreachable_reason(_conn_error())
        self.assertIsNotNone(reason)
        self.assertIn("Can't reach an LLM at", reason or "")

    def test_a_timeout_says_nothing_about_reaching_it(self) -> None:
        timeout = APITimeoutError(request=httpx.Request("POST", "http://llm.test/v1/chat/completions"))
        # FAILS if a slow model marks its connection unreachable (the timeout subclasses the connection error).
        self.assertIsNone(_engine().unreachable_reason(timeout))

    def test_a_timeout_connecting_is_unreachable_as_the_check_says(self) -> None:
        timeout = APITimeoutError(request=httpx.Request("POST", "http://llm.test/v1/chat/completions"))
        timeout.__cause__ = httpx.ConnectTimeout("no route")
        # FAILS (None) if a run and the check classify a connect timeout differently.
        self.assertIn("Can't reach an LLM at", _engine().unreachable_reason(timeout) or "")

    def test_an_answer_with_an_error_says_nothing_about_reaching_it(self) -> None:
        self.assertIsNone(_engine().unreachable_reason(EngineRequestRejected("bad key")))


class ProbeTests(SimpleTestCase):
    """The standalone, Django-free /v1/models probe the quickstart shells out to."""

    def test_lists_model_ids(self) -> None:
        resp = httpx.Response(200, json={"data": [{"id": "a"}, {"id": "b"}]}, request=httpx.Request("GET", "http://x"))
        with mock.patch("engine.scripts.probe.httpx.get", return_value=resp):
            self.assertEqual(probe.probe_models("http://llm.test/v1"), ["a", "b"])

    def test_unreachable_is_empty(self) -> None:
        with mock.patch("engine.scripts.probe.httpx.get", side_effect=httpx.ConnectError("refused")):
            self.assertEqual(probe.probe_models("http://llm.test/v1"), [])

    def test_classify_success_returns_models_and_no_reason(self) -> None:
        resp = httpx.Response(200, json={"data": [{"id": "a"}]}, request=httpx.Request("GET", "http://x"))
        with mock.patch("engine.scripts.probe.httpx.get", return_value=resp):
            self.assertEqual(probe._classify("http://llm.test/v1", "", 5.0), (["a"], None))

    def test_classify_reports_why_each_failure_happened(self) -> None:
        # The quickstart surfaces this reason so a failed probe isn't a blank
        # miss: each distinct cause gets a distinct, human-readable substring.
        req = httpx.Request("GET", "http://x")
        responses = {
            "no models": httpx.Response(200, json={"data": []}, request=req),
            "401": httpx.Response(401, json={}, request=req),
            "/v1": httpx.Response(404, text="nope", request=req),
        }
        for needle, resp in responses.items():
            with mock.patch("engine.scripts.probe.httpx.get", return_value=resp):
                models, reason = probe._classify("http://llm.test/v1", "", 5.0)
            self.assertEqual(models, [])
            self.assertIsNotNone(reason)
            self.assertIn(needle, reason or "")
        with mock.patch("engine.scripts.probe.httpx.get", side_effect=httpx.ConnectError("refused")):
            models, reason = probe._classify("http://llm.test/v1", "", 5.0)
        self.assertEqual(models, [])
        self.assertIn("could not connect", reason or "")


class ChecksTests(SimpleTestCase):
    """engine.W001 warns (never errors) when ENGINE_BASE_URL is set without
    ENGINE_MODEL (nothing would be handed off), so `up` boots."""

    def test_warns_when_model_unset(self) -> None:
        with self.settings(ENGINE_BASE_URL="http://llm.test/v1", ENGINE_MODEL=""):
            self.assertEqual([w.id for w in checks.engine_model_configured()], ["engine.W001"])

    def test_no_warning_when_model_set(self) -> None:
        with self.settings(ENGINE_BASE_URL="http://llm.test/v1", ENGINE_MODEL="qwen2.5:7b"):
            self.assertEqual(checks.engine_model_configured(), [])

    def test_no_warning_without_an_address(self) -> None:
        with self.settings(ENGINE_BASE_URL="", ENGINE_MODEL=""):
            self.assertEqual(checks.engine_model_configured(), [])


class ExternalContentPromptTests(SimpleTestCase):
    """external_content (a fetched linked article) is folded into the judge
    prompt only when the caller provides it."""

    def _user_prompt(self, **kw) -> str:
        params = _engine()._chat_params(model="m", instructions="rust", payload=PAYLOAD, **kw)
        return params["messages"][1]["content"]

    def test_external_content_included_when_given(self) -> None:
        prompt = self._user_prompt(external_content="THE FETCHED ARTICLE BODY")
        self.assertIn("THE FETCHED ARTICLE BODY", prompt)
        self.assertIn("[LINKED_ARTICLE_", prompt)  # nonce'd open marker

    def test_no_linked_article_section_without_external_content(self) -> None:
        self.assertNotIn("[LINKED_ARTICLE_", self._user_prompt())

    def test_fence_markers_use_a_per_call_nonce_named_in_the_system_rule(self) -> None:
        import re

        def chat(body: str) -> dict:
            return _engine()._chat_params(model="m", instructions="rust", payload=PAYLOAD, external_content=body)

        params = chat("body one")
        system, user = params["messages"][0]["content"], params["messages"][1]["content"]
        m = re.search(r"\[LINKED_ARTICLE_([0-9a-f]+)\]", user)
        assert m is not None
        nonce = m.group(1)
        self.assertIn(f"[/LINKED_ARTICLE_{nonce}]", user)  # open + close share the nonce
        self.assertIn(f"[LINKED_ARTICLE_{nonce}]", system)  # the system rule names the exact markers
        # fresh nonce each call -> a forged close from a prior/guessed value can't match
        self.assertNotIn(nonce, chat("body two")["messages"][1]["content"])

    def test_over_length_external_content_is_marked_truncated(self) -> None:
        prompt = self._user_prompt(external_content="x" * 9000)
        self.assertIn("truncated", prompt)
        self.assertLess(prompt.count("x"), 9000)  # the body was clipped, not sent whole

    def test_short_external_content_is_not_marked_truncated(self) -> None:
        self.assertNotIn("truncated", self._user_prompt(external_content="a short article body"))
