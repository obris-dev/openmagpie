"""`OpenAICompatCheckOperation(settings).run()`: check an LLM connection with
a keyed read of the models it serves (`GET <address>/models`, the call
every OpenAI-compatible server answers; every page of a list that pages,
as Anthropic's does), through the outbound policy
(`common.safe_http`: checked, pinned when private addresses are blocked,
never following a redirect, the answer bounded). Says what it answered
under the setting it's about, with the models it serves."""

from __future__ import annotations

import logging

import httpx
from django.conf import settings as django_settings
from pydantic import ValidationError

from common.safe_http import GUARDED_MAX_BYTES, ResponseOutOfBounds, SsrfBlocked, guarded_request, outbound_block_reason
from integrations.checks import ConnectionCheckBase
from openmagpie_schema.connection_checks import ConnectionCheckResponse, LLMCheckResponse
from openmagpie_schema.connection_reports import LLM_REPORT_MODELS_MAX, llm_serves
from openmagpie_schema.connections import OpenAICompatSettings

from ..reach import reached_url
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
    REFUSED,
    REFUSED_BARE,
    RESOLVES_BLOCKED,
    SLOW,
    TOO_BIG,
    unreachable,
)
from .models_list import ANTHROPIC_VERSION, MODELS_PATH, POLICY, ModelList, Refusal
from .nearby import answers_at, nearby_addresses

logger = logging.getLogger("integrations.openai_compat")

# The check runs on every save and every Check connection: short.
CHECK_TIMEOUT_SECONDS = 5

# The settings a refusal is filed under (as a save's 400 names them).
ADDRESS = OpenAICompatSettings.ADDRESS_FIELD
(KEY,) = OpenAICompatSettings.SECRET_FIELDS
MODEL = OpenAICompatSettings.MODEL_FIELD
# The most models a check returns (a step's Model picker lists them all; a
# connection's report keeps as many).
MODELS_MAX = LLM_REPORT_MODELS_MAX
# A list that pages: as many as one page holds, then the next after its last.
PAGE_SIZE = 1000
PAGES_MAX = 5
# How much of a refusal's own words a check repeats.
SAID_MAX = 200


class OpenAICompatCheckOperation(ConnectionCheckBase[OpenAICompatSettings]):
    """The models it serves, or what's wrong under the field it's about.
    After an address that can't be reached or isn't the API, `suggest_fix`
    says the nearby one that answers (`answers_at`, `nearby.py`)."""

    SETTINGS = OpenAICompatSettings

    def __init__(self, settings: OpenAICompatSettings) -> None:
        super().__init__(settings)
        # Where it's called (`reach`); every message names `settings.base_url`, as typed.
        self.reached_url = reached_url(settings.base_url, django_settings.LLM_LOCALHOST_ALIAS)

    def run(self) -> LLMCheckResponse:
        result = super().run()
        if not isinstance(result, LLMCheckResponse):
            raise TypeError(f"an LLM check answers an LLMCheckResponse, not a {type(result).__name__}")
        return result

    def suggest_fix(self, answer: ConnectionCheckResponse) -> LLMCheckResponse:
        """An address refused in a way another near it could fix, with the
        nearby one that answers (`answers_at`, None when none does)."""
        if not isinstance(answer, LLMCheckResponse):
            raise TypeError(f"an LLM check suggests a fix for an LLMCheckResponse, not a {type(answer).__name__}")
        if not isinstance(answer, _AddressRefused):
            return answer
        return answer.model_copy(update={"answers_at": answers_at(nearby_addresses(self.settings.base_url))})

    def _check(self) -> LLMCheckResponse:
        server = self.settings.base_url
        url = self.reached_url + MODELS_PATH
        # The outbound rule judges the address as typed, as a run's does
        # (`usable_of`); the pinned connection judges where it's called.
        if reason := outbound_block_reason(server + MODELS_PATH, resolve_dns=False, policy=POLICY):
            return _refused(BLOCKED.format(server=server, reason=reason), ADDRESS)
        served: list[str] = []
        params: dict[str, str | int] = {"limit": PAGE_SIZE}
        # Whether the server has more than was read (pages past the cap).
        more = False
        for _ in range(PAGES_MAX):
            answer = self._get(url, params)
            if isinstance(answer, LLMCheckResponse):
                return answer
            if not httpx.codes.is_success(answer.status_code):
                return self._said(answer)
            try:
                page = ModelList.model_validate_json(answer.content)
            except ValidationError:
                return _address_refused(NOT_THE_API.format(server=server), answered=True)
            served += [model.id for model in page.data]
            more = bool(page.has_more and page.last_id)
            if not more or len(served) >= MODELS_MAX:
                break
            params = {"limit": PAGE_SIZE, "after_id": page.last_id or ""}
        return self._listed(sorted(set(served)), complete=not more)

    def _get(self, url: str, params: dict[str, str | int]) -> httpx.Response | LLMCheckResponse:
        """One page of the list, or what's wrong when the server can't be asked."""
        server = self.settings.base_url
        headers = dict([ANTHROPIC_VERSION])
        if self.settings.api_key:
            headers["Authorization"] = f"Bearer {self.settings.api_key}"
        try:
            return guarded_request(
                "GET", url, timeout=CHECK_TIMEOUT_SECONDS, headers=headers, params=params, policy=POLICY
            )
        except SsrfBlocked:
            return _refused(BLOCKED.format(server=server, reason=RESOLVES_BLOCKED), ADDRESS)
        except ResponseOutOfBounds:
            # It answered, with more than a model list, or too slowly to finish one.
            return _address_refused(TOO_BIG.format(server=server, size=GUARDED_MAX_BYTES >> 20), answered=True)
        except httpx.InvalidURL:
            # One the address checks let through but the HTTP client won't
            # call: said, not a 500.
            return _refused(NOT_CALLABLE.format(server=server), ADDRESS)
        except httpx.ConnectTimeout:
            return _address_refused(unreachable(server, self.reached_url))
        except httpx.TimeoutException:
            # Connected, then slow: it answers (a run's timeout says nothing either).
            return _refused(SLOW.format(server=server, seconds=CHECK_TIMEOUT_SECONDS), ADDRESS, answered=True)
        except httpx.HTTPError as exc:
            # The log names where it was called too, when that's elsewhere: an operator's to read.
            called = "" if self.reached_url == server else f" (called at {self.reached_url})"
            logger.info("openai_compat check: %s at %s%s", type(exc).__name__, server, called)
            return _address_refused(unreachable(server, self.reached_url))

    def _listed(self, served: list[str], *, complete: bool) -> LLMCheckResponse:
        """The models it serves; a list without the default model refuses it,
        with the list to pick from (a check with none picked yet just lists
        them), unless the list may be cut short and so can't say."""
        server = self.settings.base_url
        model = self.settings.default_model
        if complete and served and model and not llm_serves(served, model):
            error = MODEL_NOT_SERVED.format(server=server, model=model)
            return LLMCheckResponse(ok=False, answered=True, error=error, field=MODEL, models=served[:MODELS_MAX])
        return LLMCheckResponse(ok=True, answered=True, models=served[:MODELS_MAX])

    def _said(self, response: httpx.Response) -> LLMCheckResponse:
        """What a server that didn't list its models answered, in words,
        under its field: a 4xx it won't take again says its own reason, and
        only a 429 or a server error says to try again."""
        server, status = self.settings.base_url, response.status_code
        if httpx.codes.is_redirect(status):
            location = response.headers.get("location", "") or "somewhere it didn't say"
            return _refused(REDIRECTS.format(server=server, location=location), ADDRESS, answered=True)
        if status in (httpx.codes.UNAUTHORIZED, httpx.codes.FORBIDDEN):
            words = KEY_REFUSED if self.settings.api_key else KEY_NEEDED
            return _refused(words.format(server=server), KEY, answered=True)
        if status == httpx.codes.NOT_FOUND:
            return _address_refused(NO_API.format(server=server), answered=True)
        if httpx.codes.is_client_error(status) and status != httpx.codes.TOO_MANY_REQUESTS:
            said = _said_of(response)
            if said:
                return _refused(REFUSED.format(server=server, status=status, said=said), ADDRESS, answered=True)
            words = REFUSED_BARE.format(server=server, status=status)
            if status == httpx.codes.BAD_REQUEST:
                # A bare 400 is what an https port says to plain http: not the API.
                return _address_refused(words, answered=True)
            return _refused(words, ADDRESS, answered=True)
        # A server error (a gateway in front of an LLM that's down, one failing)
        # isn't the LLM answering.
        answered = not httpx.codes.is_server_error(status)
        return _refused(OTHER.format(server=server, status=status), ADDRESS, answered=answered)


def _said_of(response: httpx.Response) -> str:
    """A refusal's own words (`error.message`), cut short; empty when it
    sent none."""
    try:
        said = Refusal.model_validate_json(response.content).error.message.strip()
    except ValidationError:
        return ""
    return said if len(said) <= SAID_MAX else said[: SAID_MAX - 1] + "…"


def _refused(error: str, field: str, *, answered: bool = False) -> LLMCheckResponse:
    return LLMCheckResponse(ok=False, answered=answered, error=error, field=field)


class _AddressRefused(LLMCheckResponse):
    """A refusal of the address that another address near it could fix:
    `suggest_fix` tries them. Read and sent as any
    `LLMCheckResponse`."""


def _address_refused(error: str, *, answered: bool = False) -> _AddressRefused:
    """The address refused in a way another one near it could fix (it can't
    be reached, or what answered isn't the API)."""
    return _AddressRefused(ok=False, answered=answered, error=error, field=ADDRESS)
