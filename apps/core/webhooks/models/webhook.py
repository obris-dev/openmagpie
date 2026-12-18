from django.db import models
from django.utils.translation import gettext_lazy as _

from common.models import BaseModel
from openmagpie_schema.webhooks import WEBHOOK_NAME_MAX


class Webhook(BaseModel):
    """An account's saved webhook: a name, where it sends and how it signs
    in. The target itself (url, method, headers, auth: a `WebhookTarget`
    dump) is in the vault (`secret_id`, a `vault.Secret`), since its URL,
    header values and sign-in are all secrets; `shown` is what every read
    shows (the method and the target masked, `WebhookTarget.target_redacted`),
    written whenever the target changes what it shows, never read to send. Set up once in
    Settings | Webhooks; read and written only through `WebhookService`."""

    user_id = models.CharField(_("user id"), max_length=26)
    account_id = models.CharField(_("account id"), max_length=26)
    name = models.CharField(_("name"), max_length=WEBHOOK_NAME_MAX)
    shown = models.JSONField(_("shown"), default=dict)
    secret_id = models.CharField(_("secret id"), max_length=26)

    class Meta:
        # The list: an account's newest first (`-id`), a page at a time. The
        # unique name constraint covers lookups by name.
        indexes = [models.Index(fields=["account_id", "id"], name="webhook_acct_id_idx")]
        constraints = [
            models.UniqueConstraint(fields=["account_id", "name"], name="uniq_webhook_account_name"),
        ]

    def __str__(self) -> str:
        return f"Webhook({self.id}, {self.name})"
