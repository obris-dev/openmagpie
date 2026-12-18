from django.apps import AppConfig


class WebhooksConfig(AppConfig):
    name = "webhooks"

    def ready(self) -> None:
        # The vault's sweep asks which secrets saved webhooks still point at.
        from vault.owners import register_owner

        from .services import SECRET_OWNER_KIND, WebhookService

        register_owner(SECRET_OWNER_KIND, WebhookService.Global.secret_id_by_webhook_id)
