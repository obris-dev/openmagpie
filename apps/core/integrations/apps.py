from django.apps import AppConfig


class IntegrationsConfig(AppConfig):
    name = "integrations"

    def ready(self) -> None:
        # The vault's sweep asks which secrets connections still point at.
        from vault.owners import register_owner

        from .services import SECRET_OWNER_KIND, ConnectionService

        register_owner(SECRET_OWNER_KIND, ConnectionService.Global.secret_id_by_connection_id)
