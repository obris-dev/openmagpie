from django.apps import AppConfig


class EngineConfig(AppConfig):
    name = "engine"

    def ready(self) -> None:
        # Register the system checks (the ENGINE_* settings handed to the first accounts).
        from engine import checks  # noqa: F401
