"""Engine registry: the engine an LLM step runs on, built from one of the
account's LLM connections (`integrations`, `ConnectionService.usable_llm`):
the one the step is pinned to (`connection_id`), else the account's default.

A connection's kind is the API it speaks, and each kind has one engine class
(`ENGINES`): `OpenAICompatEngine` for every server that speaks OpenAI's API.
A new API (Anthropic's) is a kind of its own with its own engine, one entry
here. A step's free-string `engine.kind` is still validated against `kinds()`.
Engines are built once per connection's settings and kept (`_built`), so a
drain doesn't build a client per run, and an edit of the connection (new
settings) builds a new one.
"""

from __future__ import annotations

from functools import lru_cache

from django.conf import settings

from integrations.services import ConnectionService
from openmagpie_schema.connections import ConnectionKind, ConnectionSettingsBase, OpenAICompatSettings, settings_class

from .engines import Engine, OpenAICompatEngine

# The engine for each LLM kind of connection.
ENGINES: dict[ConnectionKind, type[OpenAICompatEngine]] = {ConnectionKind.OPENAI_COMPAT: OpenAICompatEngine}
# The kind a step's empty `engine.kind` means (the one engine there is).
DEFAULT_KIND = OpenAICompatEngine.kind
# How many connections' engines are kept built at once.
_KEPT_ENGINES = 64

# A test's stub, used in place of every connection's engine (`register`).
_override: Engine | None = None


def engine_for(account_id: str, connection_id: str | None = None) -> Engine:
    """The engine for the account's LLM connection `connection_id`, or its
    default one when None. Raises `integrations.services.ConnectionNeeded`
    when there's none to use (none at all, its key unreadable, its address
    blocked)."""
    if _override is not None:
        return _override
    usable = ConnectionService(account_id=account_id).usable_llm(connection_id)
    return engine_of(usable.settings)


def engine_of(connection: ConnectionSettingsBase) -> Engine:
    """The engine for an LLM connection's settings (built once per settings)."""
    return _built(connection.KIND, connection.model_dump_json())


@lru_cache(maxsize=_KEPT_ENGINES)
def _built(kind: ConnectionKind, settings_json: str) -> Engine:
    """An engine for one connection's settings (their JSON, so equal
    settings share one); raises for a kind with no engine."""
    engine_cls = ENGINES.get(kind)
    if engine_cls is None:
        raise ValueError(f"no engine for connection kind {kind!r}: add one to ENGINES")
    connection = settings_class(kind).model_validate_json(settings_json)
    assert isinstance(connection, OpenAICompatSettings)  # the one engine's settings
    return engine_cls(
        base_url=connection.base_url,
        default_model=connection.default_model,
        api_key=connection.api_key,
        max_retries=settings.ENGINE_MAX_RETRIES,
        reasoning_effort=connection.reasoning_effort.value if connection.reasoning_effort else "",
    )


def kinds() -> list[str]:
    """Recognized engine kinds. Used by config validation to reject a bad
    `engine.kind` at save time rather than mid-poll."""
    return [engine_cls.kind for engine_cls in ENGINES.values()]


def register(engine: Engine | None) -> None:
    """Use `engine` for every connection (test-only: stubs the LLM); None
    goes back to each connection's own."""
    global _override
    _override = engine
