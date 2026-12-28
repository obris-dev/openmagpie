from django.db import models
from django.utils.translation import gettext_lazy as _

from common.models import KIND_MAX_LENGTH, BaseModel


class Connection(BaseModel):
    """What an account keeps to work with another service on its own behalf
    (an OpenBower server and API key, an LLM it runs steps on): its kind (one
    per account), its settings in the clear (`settings`, the server's
    address) and its secrets in the vault (`secret_id`, a `vault.Secret`
    holding a JSON object of its secret fields). Set up once through the API (`magpie connection`); read
    and written only through `ConnectionService`, which masks the secrets on
    every read and opens them only when one is about to be used."""

    user_id = models.CharField(_("user id"), max_length=26)
    account_id = models.CharField(_("account id"), max_length=26)
    kind = models.CharField(_("kind"), max_length=KIND_MAX_LENGTH)
    settings = models.JSONField(_("settings"), default=dict)
    secret_id = models.CharField(_("secret id"), max_length=26)

    class Meta:
        # The list: an account's newest first (`-id`), a page at a time. One
        # connection of each kind per account (every read is "the account's
        # OpenBower connection"); a kind that allows several adds a name to
        # this key when it lands.
        indexes = [models.Index(fields=["account_id", "id"], name="connection_acct_id_idx")]
        constraints = [
            models.UniqueConstraint(fields=["account_id", "kind"], name="uniq_connection_account_kind"),
        ]

    def __str__(self) -> str:
        return f"Connection({self.id}, {self.kind})"


class ConnectionSeed(BaseModel):
    """A one-time hand-off spent (`key`, one row each): the server's own LLM
    settings (`ENGINE_*`) given to the accounts there when it ran
    (`integrations.operations.seed.LLMConnectionSeed`). Its row is the
    claim, so two starts or signups at once hand it off once."""

    key = models.CharField(_("key"), max_length=KIND_MAX_LENGTH, unique=True)

    def __str__(self) -> str:
        return f"ConnectionSeed({self.key})"
