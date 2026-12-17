from django.db import models
from django.utils.translation import gettext_lazy as _

from common.models import BaseModel
from openmagpie_schema.webhooks import WEBHOOK_NAME_MAX


class Webhook(BaseModel):
    """An account's saved webhook: a name, and where it sends and how it
    signs in (`target`, a `WebhookTarget` dump: url, method, headers, auth,
    its secrets as typed). Set up once in Settings | Webhooks; read and
    written only through `WebhookService`, which masks the secrets on every
    read."""

    user_id = models.CharField(_("user id"), max_length=26)
    account_id = models.CharField(_("account id"), max_length=26)
    name = models.CharField(_("name"), max_length=WEBHOOK_NAME_MAX)
    target = models.JSONField(_("target"), default=dict)

    class Meta:
        # The list: an account's newest first (`-id`), a page at a time. The
        # unique name constraint covers lookups by name.
        indexes = [models.Index(fields=["account_id", "id"], name="webhook_acct_id_idx")]
        constraints = [
            models.UniqueConstraint(fields=["account_id", "name"], name="uniq_webhook_account_name"),
        ]

    def __str__(self) -> str:
        return f"Webhook({self.id}, {self.name})"
