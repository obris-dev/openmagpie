"""Mapping an OpenAI-client failure to the engine's outcome.

Which SDK exception is a PERMANENT config defect (raised as EngineRequestRejected,
which the drain records as terminal ERRORED and never retries) vs a TRANSIENT failure
(re-raised so the drain records a recoverable FAILED and retries it). Its own module
because the classification has grown (auth, endpoint/model, malformed body, a
refused reasoning effort, temperature-locked reasoning models, rate limits) and the engine's `_complete` should
read as the request FLOW, not the error taxonomy.
"""

from __future__ import annotations

import logging
from typing import Any, NoReturn

import httpx
from openai import (
    APIConnectionError,
    APITimeoutError,
    AuthenticationError,
    BadRequestError,
    NotFoundError,
    OpenAIError,
    PermissionDeniedError,
    RateLimitError,
    UnprocessableEntityError,
)

from common.safe_http import SsrfBlocked
from integrations.openai_compat import words as check_words

from ..base import EngineAddressBlocked, EngineRequestRejected

logger = logging.getLogger("engine")


def blocked_words(exc: BaseException, *, base_url: str) -> str | None:
    """Why the call never left: this server's outbound rule refused the
    address the LLM's name resolved to (`SsrfBlocked`, under the SDK's
    connection error), or None. Not transient: every retry is refused too."""
    cause: BaseException | None = exc
    while cause is not None:
        if isinstance(cause, SsrfBlocked):
            return check_words.BLOCKED.format(server=base_url, reason=check_words.RESOLVES_BLOCKED)
        cause = cause.__cause__ or cause.__context__
    return None


def unreachable_words(exc: BaseException, *, base_url: str, reached_url: str) -> str | None:
    """Why a call that raised `exc` never reached the LLM (it can't be
    connected to, or the outbound rule refused its address), in the words
    the connection's check uses for the same thing; None when it answered,
    or connected and only answered slowly (as the check: a connect timeout
    is unreachable, any later one says nothing). `base_url` is the address
    as typed, `reached_url` where it was called."""
    if not isinstance(exc, APIConnectionError | EngineAddressBlocked):
        return None
    if isinstance(exc, APITimeoutError) and not _caused_by(exc, httpx.ConnectTimeout):
        return None
    if words := blocked_words(exc, base_url=base_url):
        return words
    return check_words.unreachable(base_url, reached_url)


def _caused_by(exc: BaseException, kind: type[BaseException]) -> bool:
    cause: BaseException | None = exc
    while cause is not None:
        if isinstance(cause, kind):
            return True
        cause = cause.__cause__ or cause.__context__
    return False


def raise_for_completion_error(exc: OpenAIError, *, base_url: str, params: dict[str, Any]) -> NoReturn:
    """Classify a chat-completion failure and always raise: EngineRequestRejected for a
    permanent 4xx config defect, or the original exception re-raised for a transient one
    (RateLimit / 5xx / timeout / connection) that the drain retries. `params` carries the
    request so a rejection message can name the value we sent."""
    if words := blocked_words(exc, base_url=base_url):
        raise EngineAddressBlocked(f"{words} Point the connection at an address this server may call.") from exc
    if isinstance(exc, AuthenticationError | PermissionDeniedError):
        raise EngineRequestRejected(
            f"the LLM at {base_url} rejected auth ({exc.status_code}); check the connection's API key"
        ) from exc
    if isinstance(exc, NotFoundError):
        raise EngineRequestRejected(
            f"the LLM at {base_url} has no such endpoint/model ({exc.status_code}); "
            f"check the connection's address and the model"
        ) from exc
    if isinstance(exc, BadRequestError | UnprocessableEntityError):
        _raise_bad_request(exc, base_url=base_url, params=params)
    if isinstance(exc, RateLimitError):
        # A 429 that outlived the SDK's own backoff (ENGINE_MAX_RETRIES). Emit a distinct
        # WARNING so it stays greppable while tuning WATCH_RUN_DRAIN_CONCURRENCY, rather
        # than blending into the generic transient-failure log ; still transient below.
        logger.warning(
            "engine rate-limited (429) at %s, past its retries. Lower WATCH_RUN_DRAIN_CONCURRENCY "
            "or raise ENGINE_MAX_RETRIES if this persists.",
            base_url,
        )
        raise exc
    # InternalServerError / APITimeoutError / APIConnectionError / any other OpenAIError:
    # transient, so re-raise unchanged and let the drain record a recoverable FAILED.
    raise exc


def _raise_bad_request(
    exc: BadRequestError | UnprocessableEntityError, *, base_url: str, params: dict[str, Any]
) -> NoReturn:
    """A 400/422. One whose `param` is `reasoning_effort` refuses the
    connection's reasoning effort we sent and says so. Any other while we sent it says,
    after its own message, that it was sent: backends word that refusal in their
    own ways (Ollama sets no `param`), so it's named as sent, never guessed from
    the words. A 4xx that refuses the temperature we send means deterministic (greedy)
    scoring is off on this model; say so plainly instead of blaming structured outputs.
    Trust OpenAI's `param` (where temperature is actually locked); the text fallback is
    refusal-shaped so a multi-param 400 or a payload that merely echoes "temperature"
    can't misfire it (non-OpenAI backends may not set `param`)."""
    text = str(exc).lower()
    param = getattr(exc, "param", None)
    effort = params.get("reasoning_effort") or ""
    if effort and param == "reasoning_effort":
        raise EngineRequestRejected(
            f"the LLM at {base_url} rejected reasoning_effort={effort!r} ({exc.status_code}): "
            f"set the connection's reasoning to a value this model takes, or turn it off so the field isn't sent.",
            reasoning_effort_sent=effort,
        ) from exc
    sent = (
        f" Reasoning {effort!r} was sent; if this model doesn't think, turn the connection's reasoning off."
        if effort
        else ""
    )
    if param == "temperature" or ("temperature" in text and ("does not support" in text or "unsupported" in text)):
        raise EngineRequestRejected(
            f"the LLM at {base_url} rejected temperature={params.get('temperature')!r} "
            f"({exc.status_code}): this model accepts only its default temperature, so "
            f"deterministic (greedy) scoring is unavailable and its judgments vary between "
            f"runs on the same input. Pick a model that accepts temperature=0 "
            f"for reproducible scores (some reasoning models lock temperature to their default).{sent}",
            reasoning_effort_sent=effort,
        ) from exc
    raise EngineRequestRejected(
        f"the LLM at {base_url} rejected the request as malformed ({exc.status_code}); "
        f"it may not support OpenAI structured outputs (json_schema); check the connection's address and the model.{sent}",
        reasoning_effort_sent=effort,
    ) from exc
