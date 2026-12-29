"""Engine registry: the engine an LLM step runs on, built from the LLM
connection it names, else the account's default (`integrations`,
`ConnectionService.usable_llm`).

An LLM connection's settings name the API it speaks (`api`), and each API
has one entry in `ENGINES` building its engine from those settings:
`OpenAICompatEngine` for every server that speaks OpenAI's API. A new API
(Anthropic's) is a settings model of the same `llm` kind with its own engine,
one entry here. A step's free-string `engine.kind` is still validated against
`kinds()`.
Engines are built once per connection's settings and kept (`_built`), so a
drain doesn't build a client per run, and an edit of the connection (new
settings) builds a new one.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import lru_cache

from django.conf import settings

from common.outbound_policy import LLM_POLICY
from integrations.services import ConnectionService
from openmagpie_schema.connections import API_FIELD, ConnectionSettingsBase, LLMApi, OpenAICompatSettings

from .connection_engine import ConnectionEngine
from .engines import Engine, OpenAICompatEngine

# Builds an API's engine from a connection's settings, the retries, whether
# private addresses are blocked and the name this server reaches its own
# machine by.
EngineBuild = Callable[[ConnectionSettingsBase, int, bool, str], Engine]


def _openai_compat(connection: ConnectionSettingsBase, max_retries: int, block_private_ips: bool, alias: str) -> Engine:
    if not isinstance(connection, OpenAICompatSettings):
        raise TypeError(f"OpenAI-compatible engine given {type(connection).__name__}")
    return OpenAICompatEngine(
        base_url=connection.base_url,
        default_model=connection.default_model,
        api_key=connection.api_key,
        max_retries=max_retries,
        reasoning_effort=connection.reasoning_effort.value if connection.reasoning_effort else "",
        block_private_ips=block_private_ips,
        localhost_alias=alias,
    )


# The engine for each API an LLM connection can speak.
ENGINES: dict[LLMApi, EngineBuild] = {LLMApi.OPENAI_COMPAT: _openai_compat}
# The kind a step's empty `engine.kind` means (the one engine there is).
DEFAULT_KIND = LLMApi.OPENAI_COMPAT.value
# How many connections' engines are kept built at once.
_KEPT_ENGINES = 64

# A test's stub, used in place of every connection's engine (`register`).
_override: Engine | None = None


def engine_for(account_id: str, connection_id: str | None) -> Engine:
    """The engine for the account's LLM connection `connection_id` (its
    default when None), bound to it
    (`ConnectionEngine`: each call says what it learned of the connection's
    server). Raises `integrations.services.ConnectionNeeded` when there's
    none to use (none at all, the one named gone, its key unreadable, its
    address blocked)."""
    if _override is not None:
        return _override
    usable = ConnectionService(account_id=account_id).usable_llm(connection_id)
    return ConnectionEngine(
        engine_of(usable.settings), account_id=account_id, connection_id=usable.connection_id, version=usable.version
    )


def engine_of(connection: ConnectionSettingsBase) -> Engine:
    """The engine for an LLM connection's settings (built once per settings);
    raises for settings of an API with no engine."""
    api = getattr(connection, API_FIELD, None)
    if api not in ENGINES:
        raise ValueError(f"no engine for {type(connection).__name__}: add its API to ENGINES")
    return _built(
        LLMApi(api),
        type(connection),
        connection.model_dump_json(),
        settings.ENGINE_MAX_RETRIES,
        LLM_POLICY.block_private_ips,
        settings.LLM_LOCALHOST_ALIAS,
    )


@lru_cache(maxsize=_KEPT_ENGINES)
def _built(
    api: LLMApi,
    settings_cls: type[ConnectionSettingsBase],
    settings_json: str,
    max_retries: int,
    block_private_ips: bool,
    alias: str,
) -> Engine:
    """An engine for one connection's settings (their JSON, so equal
    settings share one), keyed by everything else it's built from: the
    retries, this server's outbound rule for LLMs and the name it reaches
    its own machine by (`alias`)."""
    return ENGINES[api](settings_cls.model_validate_json(settings_json), max_retries, block_private_ips, alias)


def kinds() -> list[str]:
    """Recognized engine kinds. Used by config validation to reject a bad
    `engine.kind` at save time rather than mid-poll."""
    return [api.value for api in ENGINES]


def register(engine: Engine | None) -> None:
    """Use `engine` for every connection (test-only: stubs the LLM); None
    goes back to each connection's own."""
    global _override
    _override = engine
    forget_built()


def forget_built() -> None:
    """Drop every built engine, so the next is built anew (test-only: an
    engine built while a test patched the SDK client mustn't reach another)."""
    _built.cache_clear()
