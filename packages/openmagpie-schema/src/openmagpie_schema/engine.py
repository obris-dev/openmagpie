"""Engine API wire shapes.

Shared, zero-Django source of truth for `/v1/engines` responses. Each of
the account's LLM connections reports its `EngineStatus` (the connection,
its kind + default model + reachability + the upstream's loaded models), as
the server last checked it, so a caller can pre-flight engine availability
before a config save without waiting on the LLM. Its status fields are a
connection's status as every client is shown it
(`connection_status.ConnectionStatusResponse`).
"""

from pydantic import BaseModel

from .connection_status import ConnectionStatusResponse


class EngineStatus(ConnectionStatusResponse):
    """One of the account's LLM connections and its status.

    `kind` is the engine it runs on (the API it speaks, `openai_compat`).
    `default_model` is the connection's default model, the one a step
    uses when its `engine.model` is empty.
    """

    kind: str
    # The account's LLM connection this is (`/v1/connections`), and its name.
    connection_id: str | None = None
    name: str = ""
    default_model: str = ""


class EngineListResponse(BaseModel):
    """`GET /v1/engines` envelope. Each of the account's LLM connections
    (`items`), the default first, none when it has none;
    `default_connection_id` is the one a step runs on (null when the account
    has none). `default_kind` is deprecated: the engine that connection runs
    on, which no client needs (a step's engine is its connection's)."""

    items: list[EngineStatus] = []
    default_kind: str = ""
    default_connection_id: str | None = None
