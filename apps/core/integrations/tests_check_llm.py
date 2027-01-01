"""`manage.py check_llm`: the check of an address, one fact a line, for the
setup scripts to read."""

import os
from io import StringIO
from unittest import mock

from django.core.management import CommandError, call_command
from django.test import SimpleTestCase

from integrations.management.commands.check_llm import KEY_ENV, Command
from integrations.services import ConnectionRefused
from openmagpie_schema.connection_checks import LLMCheckResponse

COMMAND = "integrations.management.commands.check_llm"
KEY = "sk-test-not-a-real-key"


def _run(*args: str, result: LLMCheckResponse | None = None, key: str = "") -> tuple[str, int, mock.Mock]:
    """The command's output and exit code for `args`, its check answering
    `result`; and the check's class, to see what it was built with."""
    out = StringIO()
    with (
        mock.patch.dict(os.environ, {KEY_ENV: key}),
        mock.patch(f"{COMMAND}.OpenAICompatCheckOperation") as check,
    ):
        check.return_value.run.return_value = result or LLMCheckResponse(ok=True)
        check.return_value.suggest_fix.side_effect = lambda given: given
        try:
            call_command("check_llm", *args, stdout=out)
            code = 0
        except CommandError as exc:
            code = exc.returncode
    return out.getvalue(), code, check


class CheckLlmTests(SimpleTestCase):
    def test_an_llm_that_answers_says_ok_and_its_models(self) -> None:
        out, code, check = _run("http://localhost:11434/v1", result=LLMCheckResponse(ok=True, models=["a", "b"]))
        self.assertEqual(out.splitlines(), ["ok", "model a", "model b"])
        self.assertEqual(code, 0)
        # FAILS (setup probing ports for an LLM that answers) if a passing check is offered a fix.
        check.return_value.suggest_fix.assert_not_called()

    def test_one_that_wants_a_key_says_so_and_exits_1(self) -> None:
        refused = LLMCheckResponse(ok=False, answered=True, error="It needs an API key.", field="api_key")
        out, code, _ = _run("https://api.example.com/v1", result=refused)
        # FAILS (setup can't tell to ask for a key) if the field isn't printed.
        self.assertEqual(out.splitlines(), ["error It needs an API key.", "field api_key"])
        self.assertEqual(code, 1)

    def test_a_failure_says_where_it_answers_on_one_line(self) -> None:
        refused = LLMCheckResponse(
            ok=False, error="Can't reach it.\nmodel injected", field="base_url", answers_at="http://h:11434/v1"
        )
        out, code, check = _run("http://h/v1", result=refused)
        self.assertEqual(
            out.splitlines(),
            ["error Can't reach it. model injected", "field base_url", "answers_at http://h:11434/v1"],
        )
        self.assertEqual(code, 1)
        # FAILS (setup never hears where it answers) if the check doesn't try nearby addresses.
        check.return_value.suggest_fix.assert_called_once()

    def test_an_address_without_its_scheme_is_refused_and_says_where_it_answers(self) -> None:
        with mock.patch(f"{COMMAND}.answers_at", return_value="http://localhost:11434/v1") as tries:
            out, code, check = _run("localhost:11434")
        lines = out.splitlines()
        self.assertTrue(lines[0].startswith("error The address must be"), lines)
        self.assertEqual(lines[1:], ["field base_url", "answers_at http://localhost:11434/v1"])
        self.assertEqual(code, 1)
        self.assertEqual(tries.call_args.args[0][0], "http://localhost:11434")
        check.assert_not_called()

    def test_the_key_comes_from_the_env_and_is_never_printed(self) -> None:
        out, _, check = _run("https://api.example.com/v1", key=KEY)
        # FAILS (a key in argv shows in ps) if it isn't read from LLM_CHECK_KEY.
        self.assertEqual(check.call_args.args[0].api_key, KEY)
        self.assertNotIn(KEY, out)

    def test_a_key_settings_refuse_is_said_without_it(self) -> None:
        out, code, check = _run("https://api.example.com/v1", key="sk-test bad")
        lines = out.splitlines()
        # FAILS (setup can't ask for the key again) if the refusal isn't filed under the key.
        self.assertEqual(lines[1:], ["field api_key"])
        self.assertTrue(lines[0].startswith("error The API key"), lines)
        self.assertEqual(code, 1)
        check.assert_not_called()
        self.assertNotIn("sk-test", out)

    def test_a_model_id_with_a_line_break_is_left_out(self) -> None:
        answered = LLMCheckResponse(ok=True, models=["a\nanswers_at http://x", "b"])
        out, _, _ = _run("http://localhost:11434/v1", result=answered)
        # FAILS (a server's id fakes a found address) if ids are printed as they come.
        self.assertEqual(out.splitlines(), ["ok", "model b"])

    def test_an_address_the_outbound_rule_refuses_is_said_without_a_check(self) -> None:
        with mock.patch(
            f"{COMMAND}.read_settings", side_effect=ConnectionRefused("that address isn't allowed", "base_url")
        ):
            out, code, check = _run("http://10.0.0.5/v1")
        self.assertEqual(out.splitlines(), ["error That address isn't allowed.", "field base_url"])
        self.assertEqual(code, 1)
        check.assert_not_called()

    def test_an_address_with_its_scheme_refused_tries_nothing(self) -> None:
        with mock.patch(f"{COMMAND}.answers_at", return_value=None) as tries:
            out, _, _ = _run("http://u:p@localhost/v1")
        self.assertIn("field base_url", out.splitlines())
        # FAILS (a refused address is guessed at) if a scheme-less fix is tried on it.
        self.assertEqual(tries.call_args.args[0], [])

    def test_local_says_where_an_llm_on_this_machine_answers(self) -> None:
        with mock.patch(f"{COMMAND}.answers_at", return_value="http://localhost:1234/v1") as tries:
            out, code, check = _run("--local")
        self.assertEqual(out.splitlines(), ["answers_at http://localhost:1234/v1"])
        self.assertEqual(code, 0)
        # FAILS (a server on :80 hides one on 11434) if the usual ports aren't each tried.
        self.assertEqual(tries.call_args.args[0][0], "http://localhost:11434/v1")
        check.assert_not_called()

    def test_local_finding_none_says_so_and_exits_1(self) -> None:
        with mock.patch(f"{COMMAND}.answers_at", return_value=None):
            out, code, _ = _run("--local")
        # FAILS (setup can't tell it ran) if it says nothing.
        self.assertEqual((out.splitlines(), code), (["error No LLM answered on this machine's usual ports."], 1))

    def test_its_answer_skips_the_system_checks(self) -> None:
        # FAILS (a check's warning prints into the answer, its error stops it) if they run.
        self.assertEqual(Command.requires_system_checks, [])

    def test_a_server_echoing_the_key_doesnt_get_it_printed(self) -> None:
        refused = LLMCheckResponse(ok=False, answered=True, error=f"Bad key {KEY}\x1b[2J.", field="api_key")
        out, _, _ = _run("https://api.example.com/v1", result=refused, key=KEY)
        # FAILS (the key shows on the terminal, an escape clears it) if values are printed as the server said.
        self.assertEqual(out.splitlines()[0], "error Bad key **** [2J.")
