"""`OpenAICompatCheckOperation(settings).run()`: check an LLM connection with
one keyed read of the models it serves (`GET <address>/models`, the call
every OpenAI-compatible server answers), through the outbound policy
(`common.safe_http`: checked, pinned when private addresses are blocked,
never following a redirect, the answer bounded). Says what it answered
under the setting it's about, with the models it serves."""

from __future__ import annotations

import logging
import time

import httpx
from pydantic import BaseModel, ValidationError

from common.safe_http import GUARDED_MAX_BYTES, ResponseOutOfBounds, SsrfBlocked, guarded_request, outbound_block_reason
from integrations.outbound import policy_of
from openmagpie_schema.connection_reports import LLM_REPORT_MODELS_MAX
from openmagpie_schema.connections import ConnectionCheckResponse, ConnectionKind, OpenAICompatSettings

from ..words import (
    BLOCKED,
    KEY_NEEDED,
    KEY_REFUSED,
    MODEL_NOT_SERVED,
    NO_API,
    NOT_CALLABLE,
    NOT_THE_API,
    OTHER,
    REDIRECTS,
    RESOLVES_BLOCKED,
    SLOW,
    TOO_BIG,
    UNREACHABLE,
)

logger = logging.getLogger("integrations.openai_compat")

MODELS_PATH = "/models"
# The outbound rules an LLM's address follows.
POLICY = policy_of(ConnectionKind.LLM)
# The check runs on every save and every Check connection: short.
CHECK_TIMEOUT_SECONDS = 5

# The settings a refusal is filed under (as a save's 400 names them).
ADDRESS = OpenAICompatSettings.ADDRESS_FIELD
(KEY,) = OpenAICompatSettings.SECRET_FIELDS
MODEL = OpenAICompatSettings.MODEL_FIELD
# The most models a check returns (a step's Model picker lists them all; a
# connection's report keeps as many).
MODELS_MAX = LLM_REPORT_MODELS_MAX


class _Model(BaseModel):
    id: str


class _ModelList(BaseModel):
    """What `/models` answers (`{"data": [{"id": ...}, ...]}`); the rest of
    each entry is the server's own."""

    data: list[_Model]


class OpenAICompatCheckOperation:
    """`OpenAICompatCheckOperation(llm).run()`: the models it serves, or
    what's wrong under the field it's about."""

    def __init__(self, llm: OpenAICompatSettings) -> None:
        self.llm = llm

    def run(self) -> ConnectionCheckResponse:
        started = time.monotonic()
        result = self._check()
        return result.model_copy(update={"duration_ms": int((time.monotonic() - started) * 1000)})

    def _check(self) -> ConnectionCheckResponse:
        server = self.llm.base_url
        url = server + MODELS_PATH
        if reason := outbound_block_reason(url, resolve_dns=False, policy=POLICY):
            return _refused(BLOCKED.format(server=server, reason=reason), ADDRESS)
        headers = {"Authorization": f"Bearer {self.llm.api_key}"} if self.llm.api_key else {}
        try:
            response = guarded_request("GET", url, timeout=CHECK_TIMEOUT_SECONDS, headers=headers, policy=POLICY)
        except SsrfBlocked:
            return _refused(BLOCKED.format(server=server, reason=RESOLVES_BLOCKED), ADDRESS)
        except ResponseOutOfBounds:
            # It answered, with more than a model list, or too slowly to finish one.
            return _refused(TOO_BIG.format(server=server, size=GUARDED_MAX_BYTES >> 20), ADDRESS, answered=True)
        except httpx.InvalidURL:
            # One the address checks let through but the HTTP client won't
            # call: said, not a 500.
            return _refused(NOT_CALLABLE.format(server=server), ADDRESS)
        except httpx.ConnectTimeout:
            return _refused(UNREACHABLE.format(server=server), ADDRESS)
        except httpx.TimeoutException:
            # Connected, then slow: it answers (a run's timeout says nothing either).
            return _refused(SLOW.format(server=server, seconds=CHECK_TIMEOUT_SECONDS), ADDRESS, answered=True)
        except httpx.HTTPError as exc:
            logger.info("openai_compat check: %s at %s", type(exc).__name__, server)
            return _refused(UNREACHABLE.format(server=server), ADDRESS)
        return self._said(response)

    def _said(self, response: httpx.Response) -> ConnectionCheckResponse:
        """What the server answered, in words, under its field. A 2xx counts
        only as a list of models; a model list without the default model
        refuses it, with the list to pick from."""
        server, status = self.llm.base_url, response.status_code
        if httpx.codes.is_success(status):
            try:
                served = sorted({model.id for model in _ModelList.model_validate_json(response.content).data})
            except ValidationError:
                return _refused(NOT_THE_API.format(server=server), ADDRESS, answered=True)
            if served and not _serves(served, self.llm.default_model):
                error = MODEL_NOT_SERVED.format(server=server, model=self.llm.default_model)
                return ConnectionCheckResponse(
                    ok=False, answered=True, error=error, field=MODEL, models=served[:MODELS_MAX]
                )
            return ConnectionCheckResponse(ok=True, answered=True, models=served[:MODELS_MAX])
        if httpx.codes.is_redirect(status):
            location = response.headers.get("location", "") or "somewhere it didn't say"
            return _refused(REDIRECTS.format(server=server, location=location), ADDRESS, answered=True)
        if status in (httpx.codes.UNAUTHORIZED, httpx.codes.FORBIDDEN):
            words = KEY_REFUSED if self.llm.api_key else KEY_NEEDED
            return _refused(words.format(server=server), KEY, answered=True)
        if status == httpx.codes.NOT_FOUND:
            return _refused(NO_API.format(server=server), ADDRESS, answered=True)
        # A server error (a gateway in front of an LLM that's down, one failing)
        # isn't the LLM answering.
        answered = not httpx.codes.is_server_error(status)
        return _refused(OTHER.format(server=server, status=status), ADDRESS, answered=answered)


def _serves(models: list[str], model: str) -> bool:
    """Whether `model` is one of `models`; a name without a tag is its
    `:latest` (Ollama lists `llama3:latest` and runs `llama3` as it)."""
    return model in models or (":" not in model and f"{model}:latest" in models)


def _refused(error: str, field: str, *, answered: bool = False) -> ConnectionCheckResponse:
    return ConnectionCheckResponse(ok=False, answered=answered, error=error, field=field)
