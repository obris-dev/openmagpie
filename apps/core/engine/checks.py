"""Engine system checks (run on `manage.py check` and before every command, so
they surface at `up`). Registered from EngineConfig.ready()."""

from typing import Any

from django.conf import settings
from django.core.checks import Warning as CheckWarning
from django.core.checks import register


@register()
def engine_model_configured(app_configs: Any = None, **kwargs: Any) -> list[CheckWarning]:
    """Warn (don't error) when ENGINE_MODEL is unset: the stack still boots so the
    operator can explore/seed, but semantic-filter runs can't judge without a
    model. A WARNING, not an Error, so it never blocks boot."""
    if settings.ENGINE_MODEL:
        return []
    return [
        CheckWarning(
            "ENGINE_MODEL is not set; semantic-filter actions can't run until it is.",
            hint=(
                "Set ENGINE_MODEL to a model your LLM serves. List a backend's models with: "
                "uv run --package openmagpie-core python -m engine.scripts.probe <ENGINE_BASE_URL> [api_key]"
            ),
            id="engine.W001",
        )
    ]


# The reasoning efforts OpenAI's API and Ollama's take. A newer backend may take
# others, so a value outside these warns rather than stopping the server.
KNOWN_REASONING_EFFORTS = ("none", "minimal", "low", "medium", "high", "xhigh", "max")


@register()
def engine_reasoning_effort_known(app_configs: Any = None, **kwargs: Any) -> list[CheckWarning]:
    """Warn (don't error) when ENGINE_REASONING_EFFORT is set to a value no known
    backend takes: a typo would otherwise fail every judgment of ENGINE_MODEL."""
    effort = settings.ENGINE_REASONING_EFFORT
    if not effort or effort in KNOWN_REASONING_EFFORTS:
        return []
    return [
        CheckWarning(
            f"ENGINE_REASONING_EFFORT is {effort!r}, which no known LLM takes; every judgment "
            "of ENGINE_MODEL is refused if yours doesn't either.",
            hint=f"Use one of {', '.join(KNOWN_REASONING_EFFORTS)}, or unset it so the field isn't sent.",
            id="engine.W002",
        )
    ]
