"""`manage.py check_llm <address>`: whether an OpenAI-compatible LLM answers
at an address, the models it serves, and, when it doesn't, the address near
it that does (the check Settings' Check connection runs, with its address
tries). `manage.py check_llm --local`: where an LLM on this machine answers,
on the usual servers' ports. The quickstart and the self-hosted install's
setup run it to set the LLM; nothing is saved and no account is read.

The key, when there is one, comes from the `LLM_CHECK_KEY` env var, so it's
never in the process's arguments. One fact a line, in this order, for a
script to read (`sed -n 's/^model //p'`):

    ok                  it answers and takes the key (or needs none)
    model <id>          each model it serves
    error <words>       what's wrong, in the check's words
    field <field>       the setting it's about: base_url or api_key
    answers_at <url>    where it answers instead (with --local: where it answers)

Core's log goes to stderr. Every run prints `ok`, `error` or (with --local)
`answers_at`; none of them means the check didn't run. Exits 0 with `ok`
(with --local, `answers_at`), 1 without, with the words on stderr too."""

import logging
import os
import re
import sys
from typing import Any, TextIO, cast

from django.core.management.base import BaseCommand, CommandError, CommandParser
from pydantic import ValidationError

from common.pydantic_errors import ROOT_KEY, pydantic_errors_to_drf
from integrations.openai_compat.operations.check import OpenAICompatCheckOperation
from integrations.openai_compat.operations.nearby import answers_at, local_addresses, typed_addresses
from integrations.services import ConnectionRefused, read_settings
from integrations.services._errors import sentence
from openmagpie_schema.connection_checks import LLMCheckResponse
from openmagpie_schema.connections import (
    API_FIELD,
    ConnectionKind,
    LLMApi,
    OpenAICompatSettings,
)

# Where the key is read from.
KEY_ENV = "LLM_CHECK_KEY"
ADDRESS = OpenAICompatSettings.ADDRESS_FIELD
(KEY,) = OpenAICompatSettings.SECRET_FIELDS
MODEL = OpenAICompatSettings.MODEL_FIELD
NONE_LOCAL = "No LLM answered on this machine's usual ports."
NOT_OK = "The LLM check didn't pass."
# Characters a terminal would act on (escapes), in a server's words.
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


class Command(BaseCommand):
    help = "Check an OpenAI-compatible LLM's address (the key from LLM_CHECK_KEY); one fact a line."
    # Its answer is read by a script: the system checks' warnings would print
    # into it, and one's error would stop it before it answers.
    requires_system_checks = []

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("address", nargs="?", help="The LLM's address, e.g. http://localhost:11434/v1.")
        parser.add_argument("--local", action="store_true", help="Find where an LLM on this machine answers.")

    def run_from_argv(self, argv: list[str]) -> None:
        """As a script runs it: its log out of the answer, and done once it's
        printed, without waiting on address tries still out."""
        _logs_to_stderr()
        try:
            super().run_from_argv(argv)
            code = 0
        except SystemExit as exc:
            code = exc.code if isinstance(exc.code, int) else 1
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(code)

    def handle(self, *args: Any, **options: Any) -> None:
        address, local = options["address"], options["local"]
        if local == (address is not None):
            raise CommandError("give an address, or --local")
        if local:
            found = answers_at(local_addresses())
            if not found:
                self.stdout.write(f"error {NONE_LOCAL}")
                raise CommandError(NONE_LOCAL, returncode=1)
            self.stdout.write(f"answers_at {found}")
            return
        api_key = os.environ.get(KEY_ENV, "")
        result = _checked(address, api_key)
        if result.ok:
            self.stdout.write("ok")
        for model in result.models:
            # An id with a line break would read as other facts; flattening it
            # would name a model the server doesn't serve.
            if model and model == _one_line(model):
                self.stdout.write(f"model {model}")
        for name, value in (("error", result.error), ("field", result.field), ("answers_at", result.answers_at)):
            if value:
                # A server that echoes the key it was sent doesn't get it printed.
                shown = value.replace(api_key, "****") if api_key else value
                self.stdout.write(f"{name} {_one_line(shown)}")
        if not result.ok:
            raise CommandError(result.error or NOT_OK, returncode=1)


def _checked(address: str, api_key: str) -> LLMCheckResponse:
    """The check of `address`, or why its settings are refused before anyone
    is asked (an address that isn't one, a key with a line break), with where
    it answers when it was typed without its scheme."""
    settings = {API_FIELD: LLMApi.OPENAI_COMPAT.value, ADDRESS: address, KEY: api_key, MODEL: ""}
    try:
        llm = read_settings(ConnectionKind.LLM, settings, for_check=True)
    except ValidationError as exc:
        field, (words, *_) = next(iter(pydantic_errors_to_drf(exc).items()))
        field = ADDRESS if field == ROOT_KEY else field
    except ConnectionRefused as exc:
        field, words = exc.field, str(exc)
    else:
        if not isinstance(llm, OpenAICompatSettings):
            raise TypeError(f"an {LLMApi.OPENAI_COMPAT.value} LLM's settings read as {type(llm).__name__}")
        check = OpenAICompatCheckOperation(llm)
        answer = check.run()
        return answer if answer.ok else check.suggest_fix(answer)
    refused = sentence(words.rstrip("."))
    found = answers_at(typed_addresses(address)) if field == ADDRESS else None
    return LLMCheckResponse(ok=False, error=refused, field=field, answers_at=found)


def _one_line(value: str) -> str:
    """`value` on one line with no control characters, so a server's words
    can't start a line a script would read as another fact, or drive the
    terminal they're shown on."""
    return " ".join(_CONTROL.sub(" ", value).split())


def _logs_to_stderr() -> None:
    """Every log handler writing to stdout writes to stderr instead, so a
    record (a traceback's lines too) can't read as a fact."""
    loggers = [logging.getLogger(), *(logging.getLogger(name) for name in logging.root.manager.loggerDict)]
    for logger in loggers:
        for handler in logger.handlers:
            if isinstance(handler, logging.StreamHandler) and handler.stream is sys.stdout:
                cast("logging.StreamHandler[TextIO]", handler).setStream(sys.stderr)
