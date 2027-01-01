"""An edit stays on the account at its service its connection already is
(`held_to_its_account`): for every kind whose report names one, a check
that reached another is refused under the kind's secret."""

from unittest import mock

from django.test import SimpleTestCase

from integrations.models import Connection
from integrations.services._connection._account import held_to_its_account
from openmagpie_schema.connection_checks import ConnectionCheckResponse, LLMCheckResponse, SlackCheckResponse
from openmagpie_schema.connections import OpenAICompatSettings
from openmagpie_schema.slack import SlackSettings

SAVED = "integrations.services._connection._account.saved_service_id"
SLACK = SlackSettings(bot_token="xoxb-test-token")
GLOBEX = SlackCheckResponse(ok=True, answered=True, workspace="Globex", workspace_id="T2")


class HeldToItsAccountTests(SimpleTestCase):
    def _held(self, answer: ConnectionCheckResponse, saved: str | None, settings=SLACK) -> ConnectionCheckResponse:
        with mock.patch(SAVED, return_value=saved):
            return held_to_its_account(answer, settings, Connection())

    def test_another_account_is_refused_under_the_secret(self) -> None:
        held = self._held(GLOBEX, "T1")
        # FAILS (an edit moving a connection's steps to another workspace's channels) if it passes.
        self.assertEqual((held.ok, held.field), (False, "bot_token"))
        self.assertEqual(
            held.error, "This bot token is for another workspace (Globex). Add it as a new Slack connection."
        )
        self.assertEqual((held.service_name(), held.service_id()), ("Globex", "T2"))

    def test_the_same_account_passes(self) -> None:
        self.assertIs(self._held(GLOBEX, "T2"), GLOBEX)

    def test_a_connection_with_no_saved_account_is_held_to_none(self) -> None:
        self.assertIs(self._held(GLOBEX, None), GLOBEX)
        self.assertIs(held_to_its_account(GLOBEX, SLACK, None), GLOBEX)

    def test_a_failed_answer_stays_as_it_is(self) -> None:
        failed = GLOBEX.model_copy(update={"ok": False, "error": "Slack didn't accept it.", "field": "bot_token"})
        self.assertIs(self._held(failed, "T1"), failed)

    def test_a_kind_naming_an_account_without_its_noun_raises(self) -> None:
        llm = OpenAICompatSettings(base_url="http://ollama.test:11434/v1", api_key="", default_model="m1")

        class _NamesAnAccount(LLMCheckResponse):
            def service_id(self) -> str | None:
                return "X"

        answer = _NamesAnAccount(ok=True)
        # FAILS (a refusal saying "another None") if a kind's entry can leave its account's noun out.
        with self.assertRaises(ValueError):
            self._held(answer, "Y", llm)
