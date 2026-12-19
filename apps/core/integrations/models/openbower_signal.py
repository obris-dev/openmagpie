from django.db import models
from django.utils.translation import gettext_lazy as _

from common.models import BaseModel
from openmagpie_schema.openbower import (
    OPENBOWER_EXTERNAL_ID_MAX,
    OPENBOWER_SIGNAL_NAME_MAX,
    OPENBOWER_SIGNAL_URL_MAX,
)


class OpenBowerSignal(BaseModel):
    """An OpenBower signal an account saved (Settings | OpenBower, `magpie
    openbower signal`): its name (the account's, not OpenBower's), OpenBower's
    id for it (`external_id`, from the webhook URL's path), the URL's scheme,
    host and port in the clear (`origin`, what every read shows, masked), the
    columns OpenBower listed when it was imported or last refreshed, and the
    webhook URL itself in the vault (`secret_id`: its path holds the signal's
    token). Read and written only through `OpenBowerSignalService`."""

    user_id = models.CharField(_("user id"), max_length=26)
    account_id = models.CharField(_("account id"), max_length=26)
    name = models.CharField(_("name"), max_length=OPENBOWER_SIGNAL_NAME_MAX)
    external_id = models.CharField(_("external id"), max_length=OPENBOWER_EXTERNAL_ID_MAX)
    origin = models.CharField(_("origin"), max_length=OPENBOWER_SIGNAL_URL_MAX)
    columns = models.JSONField(_("columns"), default=list)
    secret_id = models.CharField(_("secret id"), max_length=26)

    class Meta:
        # The list: an account's newest first (`-id`), a page at a time. A
        # name, and a signal, once per account; the unique keys cover those
        # lookups.
        indexes = [models.Index(fields=["account_id", "id"], name="openbowersignal_acct_id_idx")]
        constraints = [
            models.UniqueConstraint(fields=["account_id", "name"], name="uniq_openbowersignal_account_name"),
            models.UniqueConstraint(fields=["account_id", "external_id"], name="uniq_openbowersignal_account_external"),
        ]

    def __str__(self) -> str:
        return f"OpenBowerSignal({self.id}, {self.name})"
