from django.db import models
from django.utils.translation import gettext_lazy as _

from common.models import KIND_MAX_LENGTH, BaseModel


class Secret(BaseModel):
    """One secret value an account keeps, sealed at rest (`sealed`, a
    `SecretBox` token under `SECRETS_ENCRYPTION_KEY`). What holds it points
    at it by id (`Connection.secret_id`, `Webhook.secret_id`,
    `OpenBowerSignal.secret_id`) and says what
    the sealed string means; it records its owner back (`owner_kind`,
    `owner_id`) only so a key change can name a secret it can't open. Read and
    written only through `SecretService`, which opens one only when it's about
    to be used. Changing the key re-encrypts this one table (`rotate_secrets`)."""

    user_id = models.CharField(_("user id"), max_length=26)
    account_id = models.CharField(_("account id"), max_length=26)
    owner_kind = models.CharField(_("owner kind"), max_length=KIND_MAX_LENGTH)
    owner_id = models.CharField(_("owner id"), max_length=26)
    sealed = models.TextField(_("sealed"))

    def __str__(self) -> str:
        return f"Secret({self.id}, {self.owner_kind} {self.owner_id})"
