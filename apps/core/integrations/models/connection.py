from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from common.models import KIND_MAX_LENGTH, BaseModel
from openmagpie_schema.connections import CONNECTION_NAME_MAX, LLM_KINDS

# Sorted, so the constraints (and their migration) don't move between runs.
_LLM_KIND_VALUES = sorted(kind.value for kind in LLM_KINDS)


class Connection(BaseModel):
    """What an account keeps to work with another service on its own behalf
    (an OpenBower server and API key, an LLM it runs steps on): its kind,
    its settings in the clear (`settings`, the server's address) and its
    secrets in the vault (`secret_id`, a `vault.Secret` holding a JSON object
    of its secret fields). One per account of most kinds; several of an LLM
    kind (`LLM_KINDS`), each with a `name`, one of them the account's
    default (`is_default`, what a step that names none runs on). Read and
    written only through `ConnectionService`, which masks the secrets on
    every read and opens them only when one is about to be used."""

    user_id = models.CharField(_("user id"), max_length=26)
    account_id = models.CharField(_("account id"), max_length=26)
    kind = models.CharField(_("kind"), max_length=KIND_MAX_LENGTH)
    name = models.CharField(_("name"), max_length=CONNECTION_NAME_MAX, blank=True, default="")
    is_default = models.BooleanField(_("is default"), default=False)
    settings = models.JSONField(_("settings"), default=dict)
    secret_id = models.CharField(_("secret id"), max_length=26)

    class Meta:
        # The list: an account's newest first (`-id`), a page at a time. One
        # connection of each kind that isn't an LLM's; an LLM's are told
        # apart by name; one default.
        indexes = [models.Index(fields=["account_id", "id"], name="connection_acct_id_idx")]
        constraints = [
            models.UniqueConstraint(
                fields=["account_id", "kind"],
                condition=~Q(kind__in=_LLM_KIND_VALUES),
                name="uniq_connection_account_kind",
            ),
            models.UniqueConstraint(
                fields=["account_id", "name"],
                condition=Q(kind__in=_LLM_KIND_VALUES),
                name="uniq_llm_connection_account_name",
            ),
            models.UniqueConstraint(
                fields=["account_id"], condition=Q(is_default=True), name="uniq_connection_account_default"
            ),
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
