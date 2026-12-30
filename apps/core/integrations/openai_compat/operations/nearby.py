"""The addresses near one an LLM didn't answer at, and the first of them that
answers as an OpenAI-compatible API: what Check connection offers when the
typed address can't be reached or isn't the API ("Found one at …").

The usual mistakes, tried in this order, each changing as little as it can:
the scheme when none was typed (`localhost:11434` -> `http://`), the path
(none, Ollama's `/api`, a pasted `/v1/models` -> `/v1`), the scheme
(`https://` on a local server, `http://` on a hosted one), and, when no port
was typed and the host is on this machine or its network, the usual servers'
ports. Each is asked with no key (one may be the plain-`http` form of an
`https` address), through the outbound policy, and answers only with a model
list or an OpenAI-shaped refusal of a missing key: a web page or any other
reply doesn't count."""

from __future__ import annotations

import ipaddress
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from urllib.parse import urlsplit, urlunsplit

import httpx
from django.conf import settings
from pydantic import ValidationError

from common.safe_http import SsrfBlocked, guarded_request, outbound_block_reason
from common.ssrf import ip_is_blocked

from ..reach import LOOPBACK_HOSTS, reached_url
from .models_list import ANTHROPIC_VERSION, MODELS_PATH, POLICY, ModelList, Refusal

API_PATH = "/v1"
# The ports OpenAI-compatible servers listen on by default, earlier first
# when two answer: Ollama, LM Studio, vLLM, llama.cpp (and llamafile,
# LocalAI), the LiteLLM proxy, Jan, KoboldCpp.
USUAL_PORTS = (11434, 1234, 8000, 8080, 4000, 1337, 5001)
# A name on this machine's network, by how it ends.
LOCAL_SUFFIXES = (".local", ".lan", ".internal", ".home.arpa")
# Pasted endpoints, cut back to the API they're under.
ENDPOINTS = ("/models", "/chat/completions", "/completions", "/embeddings")
# Each try's own timeout, and the most the tries take together.
TRY_TIMEOUT_SECONDS = 2.0
TRIES_BUDGET_SECONDS = 3.0


def nearby_addresses(base_url: str) -> list[str]:
    """The addresses to try for `base_url`, in the order they're preferred,
    without `base_url` itself or a repeat."""
    parts = urlsplit(base_url.rstrip("/"))
    path = _fixed_path(parts.path)
    other = "http" if parts.scheme == "https" else "https"
    candidates = [
        urlunsplit(parts._replace(path=path)),
        urlunsplit(parts._replace(scheme=other, path=path)),
    ]
    if parts.port is None and _is_local(parts.hostname or ""):
        host = parts.netloc
        candidates += [urlunsplit(("http", f"{host}:{port}", path, "", "")) for port in USUAL_PORTS]
    seen = {base_url.rstrip("/")}
    return [c for c in candidates if not (c in seen or seen.add(c))]


def typed_addresses(address: str) -> list[str]:
    """The addresses to try for `address` typed without its scheme
    (`localhost:11434`): it with `http://`, then the ones near that. None
    when it has a scheme or is empty."""
    bare = address.strip()
    if not bare or "://" in bare:
        return []
    typed = f"http://{bare}"
    return [typed, *nearby_addresses(typed)]


def local_addresses() -> list[str]:
    """Where an LLM on this machine usually answers: localhost on each usual
    port, in the order they're preferred."""
    return [f"http://localhost:{port}{API_PATH}" for port in USUAL_PORTS]


def answers_at(candidates: list[str]) -> str | None:
    """The first of `candidates` that answers as an OpenAI-compatible API,
    asked all at once; None when none does within the budget. Returns as soon
    as one answers and every one before it has said no."""
    if not candidates:
        return None
    alias = settings.LLM_LOCALHOST_ALIAS
    pool = ThreadPoolExecutor(max_workers=len(candidates), thread_name_prefix="llm-nearby")
    futures = [pool.submit(_answers, candidate, alias) for candidate in candidates]
    deadline = time.monotonic() + TRIES_BUDGET_SECONDS
    try:
        while True:
            for candidate, future in zip(candidates, futures, strict=True):
                if not future.done():
                    break  # one before the rest hasn't said yet
                if future.exception() is None and future.result():
                    return candidate
            else:
                return None  # every one said no
            left = deadline - time.monotonic()
            if left <= 0:
                return None
            wait([f for f in futures if not f.done()], timeout=left, return_when=FIRST_COMPLETED)
    finally:
        pool.shutdown(wait=False, cancel_futures=True)


def _answers(candidate: str, alias: str) -> bool:
    """Whether `candidate` answers as an OpenAI-compatible API: a model list,
    or an OpenAI-shaped refusal (it wants a key)."""
    if outbound_block_reason(candidate + MODELS_PATH, resolve_dns=False, policy=POLICY):
        return False
    try:
        response = guarded_request(
            "GET",
            reached_url(candidate, alias) + MODELS_PATH,
            timeout=TRY_TIMEOUT_SECONDS,
            headers=dict([ANTHROPIC_VERSION]),
            params={"limit": 1},
            policy=POLICY,
        )
    except (httpx.HTTPError, SsrfBlocked):  # ResponseOutOfBounds is an httpx error
        return False
    status = response.status_code
    if status == httpx.codes.OK:
        shape: type[ModelList | Refusal] = ModelList
    elif status in (httpx.codes.UNAUTHORIZED, httpx.codes.FORBIDDEN):
        shape = Refusal
    else:
        return False
    try:
        shape.model_validate_json(response.content)
    except ValidationError:
        return False
    return True


def _fixed_path(path: str) -> str:
    """`path` as the API's: none -> /v1, Ollama's /api -> /v1, a pasted
    endpoint cut back to the API it's under; any other path as it is."""
    path = path.rstrip("/")
    if not path:
        return API_PATH
    if path.endswith("/api"):
        return path[: -len("/api")] + API_PATH
    for endpoint in ENDPOINTS:
        if path.endswith(endpoint):
            return path[: -len(endpoint)] or API_PATH
    return path


def _is_local(host: str) -> bool:
    """Whether `host` is on this machine or its network, as written (no DNS):
    a private or loopback IP, localhost, a one-label name or a local suffix."""
    try:
        return ip_is_blocked(ipaddress.ip_address(host))
    except ValueError:
        pass
    host = host.lower()
    return host in LOOPBACK_HOSTS or "." not in host or host.endswith(LOCAL_SUFFIXES)
