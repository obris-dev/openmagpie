"""An OpenAI-compatible server's model list (`GET <address>/models`): how
it's asked and what it answers, for the check (`check.py`) and its address
tries (`nearby.py`)."""

from pydantic import BaseModel

from integrations.outbound import policy_of
from openmagpie_schema.connections import ConnectionKind

MODELS_PATH = "/models"
# The outbound rules an LLM's address follows.
POLICY = policy_of(ConnectionKind.LLM)
# Sent with every models read: Anthropic reads a Bearer key only with it, and
# other OpenAI-compatible servers ignore a header they don't know.
ANTHROPIC_VERSION = ("anthropic-version", "2023-06-01")


class _Model(BaseModel):
    id: str


class ModelList(BaseModel):
    """What `/models` answers (`{"data": [{"id": ...}, ...]}`); the rest of
    each entry is the server's own. A list that pages says there's more
    (`has_more`) and the last it held (`last_id`); one that doesn't leaves
    them out."""

    data: list[_Model]
    has_more: bool = False
    last_id: str | None = None


class _Error(BaseModel):
    message: str = ""


class Refusal(BaseModel):
    """A refusal's body as OpenAI and Anthropic both send it
    (`{"error": {"message": ...}}`)."""

    error: _Error
