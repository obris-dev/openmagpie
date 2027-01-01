"""`ConnectionApi.check`: a check's answer read as its kind's check answers it."""

from __future__ import annotations

import unittest
from typing import Any
from unittest import mock

from openmagpie.api.connection import ConnectionApi
from openmagpie_schema.connection_checks import ConnectionCheckResponse, LLMCheckResponse, SlackCheckResponse


class CheckAnswerTests(unittest.TestCase):
    """The client reads a check's answer as its kind's check answers it."""

    def _answer(self, kind: str, body: dict[str, Any]) -> ConnectionCheckResponse:
        http = mock.Mock()
        http.post.return_value = body
        return ConnectionApi(http).check({"kind": kind, "settings": {}})

    def test_an_llms_answer_lists_its_models(self) -> None:
        # FAILS (`connection check` never lists an LLM's models) if the answer is read as the shared one.
        answer = self._answer("llm", {"ok": True, "models": ["m1", "m2"]})
        self.assertIsInstance(answer, LLMCheckResponse)
        self.assertEqual(answer.listed(), ["m1", "m2"])

    def test_a_slack_answer_names_its_workspace(self) -> None:
        answer = self._answer("slack", {"ok": True, "workspace": "Acme", "workspace_id": "T1"})
        self.assertIsInstance(answer, SlackCheckResponse)
        self.assertEqual((answer.service_name(), answer.service_id()), ("Acme", "T1"))

    def test_a_kind_this_cli_doesnt_know_reads_as_the_shared_answer(self) -> None:
        answer = self._answer("discord", {"ok": True, "error": None})
        self.assertIs(type(answer), ConnectionCheckResponse)
