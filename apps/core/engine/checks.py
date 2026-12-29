"""Engine system checks (run on `manage.py check` and before every command, so
they surface at `up`). Registered from EngineConfig.ready(). They hold the
server's LLM settings (`ENGINE_*`) to what an LLM connection takes, since
those are handed to the first accounts as their connection (migration
integrations 0003, `integrations.operations.seed.LLMConnectionSeedOperation`)."""

from typing import Any

from django.conf import settings
from django.core.checks import Warning as CheckWarning
from django.core.checks import register

from openmagpie_schema.connections import ReasoningEffort

# The reasoning efforts a connection takes (OpenAI's API and Ollama's).
KNOWN_REASONING_EFFORTS = tuple(effort.value for effort in ReasoningEffort)


@register()
def engine_model_configured(app_configs: Any = None, **kwargs: Any) -> list[CheckWarning]:
    """Warn (don't error) when ENGINE_BASE_URL is set without ENGINE_MODEL:
    the settings are handed to no account then, so it starts with no LLM
    connection. A WARNING, not an Error, so it never blocks boot."""
    if not settings.ENGINE_BASE_URL or settings.ENGINE_MODEL:
        return []
    return [
        CheckWarning(
            "ENGINE_BASE_URL is set but ENGINE_MODEL isn't, so no account gets an LLM connection from them.",
            hint=(
                "Set ENGINE_MODEL to a model your LLM serves, or add an LLM connection to the account. "
                "List a backend's models with: "
                "uv run --package openmagpie-core python -m engine.scripts.probe <ENGINE_BASE_URL> [api_key] "
                "(in a container, with LLM_LOCALHOST_ALIAS=host.docker.internal for an LLM on this machine)"
            ),
            id="engine.W001",
        )
    ]


@register()
def engine_reasoning_effort_known(app_configs: Any = None, **kwargs: Any) -> list[CheckWarning]:
    """Warn (don't error) when ENGINE_REASONING_EFFORT is a value a
    connection doesn't take: the rest of the settings are handed off without it."""
    effort = settings.ENGINE_REASONING_EFFORT
    if not effort or effort in KNOWN_REASONING_EFFORTS:
        return []
    return [
        CheckWarning(
            f"ENGINE_REASONING_EFFORT is {effort!r}, which an LLM connection doesn't take, so the LLM "
            "connection made from these settings has no reasoning value.",
            hint=f"Use one of {', '.join(KNOWN_REASONING_EFFORTS)}, or unset it so the field isn't sent.",
            id="engine.W002",
        )
    ]
