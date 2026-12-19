from django.apps import AppConfig


class IntegrationsConfig(AppConfig):
    name = "integrations"

    def ready(self) -> None:
        # The vault's sweep asks which secrets connections and saved signals
        # still point at.
        from vault.owners import register_owner

        from .openbower.services.signals import SECRET_OWNER_KIND as SIGNAL_OWNER_KIND
        from .openbower.services.signals import OpenBowerSignalService
        from .services import SECRET_OWNER_KIND, ConnectionService

        register_owner(SECRET_OWNER_KIND, ConnectionService.Global.secret_id_by_connection_id)
        register_owner(SIGNAL_OWNER_KIND, OpenBowerSignalService.Global.secret_id_by_signal_id)
