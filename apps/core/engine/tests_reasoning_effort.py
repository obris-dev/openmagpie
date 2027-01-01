"""ENGINE_REASONING_EFFORT: sent as `reasoning_effort` with ENGINE_MODEL's
requests when set, never when empty, named when a backend refuses it, warned
on when unknown, and shown by engine_status. Reuses `tests.py`'s client mocks."""

from __future__ import annotations

import json
from io import StringIO
from unittest import mock

import httpx
from django.core.management import CommandError, call_command
from django.test import SimpleTestCase, TestCase
from openai import BadRequestError

from accounts.services import AccountService
from auth_api.operations.signup import SignupOperation
from engine import checks
from engine.engines import EngineRequestRejected, OpenAICompatEngine
from engine.tests import PAYLOAD, _client, _patch_client
from engine.tests import _engine as _shared_engine
from integrations.services import ConnectionService
from integrations.testing import with_report_check
from openmagpie_schema.connection_checks import LLMCheckResponse
from openmagpie_schema.connections import OpenAICompatSettings, ReasoningEffort
from openmagpie_schema.watch_actions import ExtractField

JUDGED = json.dumps({"score": 0.9, "reason": "asks for one"})
EXTRACTED = json.dumps({"tool": "a listener"})
FIELDS = [ExtractField(name="tool", description="the tool asked for")]


def _engine(client: mock.MagicMock, reasoning_effort: str = "") -> OpenAICompatEngine:
    # Built inside the patch: the engine makes its OpenAI client in __init__.
    with _patch_client(client):
        return _shared_engine(reasoning_effort=reasoning_effort)


def _sent(client: mock.MagicMock) -> dict:
    return client.chat.completions.create.call_args.kwargs


class ReasoningEffortSentTests(SimpleTestCase):
    def test_judge_sends_it_when_set(self) -> None:
        client = _client(content=JUDGED)
        _engine(client, "none").judge(PAYLOAD, instructions="x")
        self.assertEqual(_sent(client)["reasoning_effort"], "none")

    def test_judge_leaves_it_out_when_empty(self) -> None:
        # Unset, the request is exactly what it was before the setting existed.
        client = _client(content=JUDGED)
        _engine(client).judge(PAYLOAD, instructions="x")
        self.assertEqual(set(_sent(client)), {"model", "messages", "temperature", "response_format"})

    def test_extract_sends_it_when_set(self) -> None:
        client = _client(content=EXTRACTED)
        _engine(client, "low").extract(PAYLOAD, fields=FIELDS)
        self.assertEqual(_sent(client)["reasoning_effort"], "low")

    def test_extract_leaves_it_out_when_empty(self) -> None:
        client = _client(content=EXTRACTED)
        _engine(client).extract(PAYLOAD, fields=FIELDS)
        self.assertNotIn("reasoning_effort", _sent(client))

    def test_a_step_on_another_model_never_gets_it(self) -> None:
        # ENGINE_MODEL is "m": a step pinned to another model judges without it,
        # and one pinned to "m" itself still gets it.
        for model, expected in (("other", None), ("m", "high")):
            with self.subTest(model=model):
                client = _client(content=JUDGED)
                _engine(client, "high").judge(PAYLOAD, instructions="x", model=model)
                self.assertEqual(_sent(client).get("reasoning_effort"), expected)
        client = _client(content=EXTRACTED)
        _engine(client, "high").extract(PAYLOAD, fields=FIELDS, model="other")
        self.assertNotIn("reasoning_effort", _sent(client))


class ReasoningEffortRefusedTests(SimpleTestCase):
    def _refused(self, *, reasoning_effort: str, message: str, body: object | None = None) -> str:
        req = httpx.Request("POST", "http://llm.test/v1/chat/completions")
        client = _client(create_error=BadRequestError(message, response=httpx.Response(400, request=req), body=body))
        try:
            _engine(client, reasoning_effort).judge(PAYLOAD, instructions="x")
        except EngineRequestRejected as exc:
            self.assertEqual(exc.reasoning_effort_sent, reasoning_effort)
            return str(exc)
        raise AssertionError("judge did not raise EngineRequestRejected")

    def test_a_refusal_by_param_names_the_setting(self) -> None:
        text = self._refused(
            reasoning_effort="none",
            message="Unsupported value",
            body={"message": "Unsupported value", "param": "reasoning_effort"},
        )
        self.assertIn("the connection's reasoning", text)
        self.assertIn("'none'", text)

    def test_any_other_refusal_says_it_was_sent_after_its_own_message(self) -> None:
        # Ollama's refusals (no `param`), and a 400 that only echoes the request.
        for message in (
            '"qwen2.5:7b" does not support thinking',
            'invalid reasoning value: "bogus" (must be "minimal", "low", "medium", "high", or "none")',
            "structured output not supported: {'reasoning_effort': 'high', 'response_format': {}}",
        ):
            with self.subTest(message=message):
                text = self._refused(reasoning_effort="high", message=message)
                self.assertIn("json_schema", text)
                self.assertIn("Reasoning 'high' was sent", text)

    def test_a_temperature_refusal_keeps_its_message_and_says_it_was_sent(self) -> None:
        text = self._refused(
            reasoning_effort="none",
            message="Unsupported value: 'temperature' does not support 0 with this model",
            body={"message": "Unsupported value", "param": "temperature"},
        )
        self.assertIn("default temperature", text)
        self.assertIn("Reasoning 'none' was sent", text)

    def test_a_400_without_it_set_is_not_blamed_on_it(self) -> None:
        text = self._refused(reasoning_effort="", message="echo: reasoning_effort was mentioned")
        self.assertNotIn("was sent", text)


class ReasoningEffortCheckTests(SimpleTestCase):
    """engine.W002 warns (never errors) on a value no known backend takes."""

    def test_warns_on_an_unknown_value(self) -> None:
        with self.settings(ENGINE_REASONING_EFFORT="off"):
            warnings = checks.engine_reasoning_effort_known()
        self.assertEqual([w.id for w in warnings], ["engine.W002"])
        self.assertIn("'off'", warnings[0].msg)

    def test_quiet_when_unset_or_known(self) -> None:
        for effort in ("", "none", "high"):
            with self.subTest(effort=effort), self.settings(ENGINE_REASONING_EFFORT=effort):
                self.assertEqual(checks.engine_reasoning_effort_known(), [])


class EngineStatusTests(TestCase):
    """engine_status reports one account's LLM connection, naming its
    reasoning effort only when it's set, and exits 1 when there's none."""

    def _status(self, effort: ReasoningEffort | None) -> str:
        user = SignupOperation(email="status@example.com", password="Str0ng-Passw0rd!").run()
        account_id = AccountService.Global.primary_account_id_for(user_id=str(user.id))
        assert account_id is not None
        llm = OpenAICompatSettings(base_url="http://llm.test/v1", default_model="m", reasoning_effort=effort)
        ConnectionService(account_id=account_id).seed(user_id=str(user.id), settings=llm)
        out = StringIO()
        with with_report_check(LLMCheckResponse(ok=True, models=["m"])):
            call_command("engine_status", stdout=out)
        return out.getvalue()

    def test_names_it_when_set(self) -> None:
        self.assertIn("reasoning effort 'none'", self._status(ReasoningEffort.NONE))

    def test_leaves_it_out_when_unset(self) -> None:
        self.assertNotIn("reasoning effort", self._status(None))

    def test_no_connection_exits_1(self) -> None:
        with self.assertRaises(CommandError):
            call_command("engine_status", stdout=StringIO())

    def test_an_email_names_its_account_and_one_without_a_connection_exits_1(self) -> None:
        self._status(None)
        SignupOperation(email="other@example.com", password="Str0ng-Passw0rd!").run()
        with with_report_check(LLMCheckResponse(ok=True, models=["m"])):
            call_command("engine_status", "--email", "Status@Example.com", stdout=StringIO())
            with self.assertRaisesMessage(CommandError, "has no LLM connection"):
                call_command("engine_status", "--email", "other@example.com", stdout=StringIO())
            with self.assertRaisesMessage(CommandError, "No account has an owner with the email"):
                call_command("engine_status", "--email", "nobody@example.com", stdout=StringIO())
