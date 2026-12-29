from django.db import models
from django.db.models.functions import Now
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from common.models import KIND_MAX_LENGTH, BaseModel
from openmagpie_schema.connections import CONNECTION_NAME_MAX


class Connection(BaseModel):
    """What an account keeps to work with another service on its own behalf
    (an OpenBower server and API key, an LLM it runs steps on): its kind,
    its settings in the clear (`settings`, the server's address) and its
    secrets in the vault (`secret_id`, a `vault.Secret` holding a JSON object
    of its secret fields). One per account of most kinds, with no name; of a
    kind that keeps several (`CONNECTION_KINDS`, an LLM's), each has a
    `name` and one is the account's default (`is_default`, what a step that
    names none runs on). Read and written only through `ConnectionService`,
    which masks the secrets on every read and opens them only when one is
    about to be used."""

    user_id = models.CharField(_("user id"), max_length=26)
    account_id = models.CharField(_("account id"), max_length=26)
    kind = models.CharField(_("kind"), max_length=KIND_MAX_LENGTH)
    name = models.CharField(_("name"), max_length=CONNECTION_NAME_MAX, blank=True, default="")
    is_default = models.BooleanField(_("is default"), default=False)
    settings = models.JSONField(_("settings"), default=dict)
    secret_id = models.CharField(_("secret id"), max_length=26)
    # What its service last reported, as its kind's report
    # (`openmagpie_schema.connection_reports`: whether it answered, when, and
    # per kind what it lists; None: not reported yet): a record of a moment,
    # written only through `services/_connection/_report.py` (in a create's
    # insert, else a column-only update that leaves `updated_at` alone, so a
    # check never makes an edit read as changed meanwhile).
    reported = models.JSONField(_("reported"), null=True, blank=True, default=None)
    # When the background pass checks it next (`check_due_connections`): now
    # for a new row, a refresh after each check (and after one that failed),
    # now again when a run reaches it after an outage. Only the pass's order;
    # when it was reported is the report's own `reported_at`.
    # A database default too, so a row inserted by code that predates the
    # column (between a deploy's migration and its rollout) is due at once.
    report_due_at = models.DateTimeField(_("report due at"), default=timezone.now, db_default=Now())

    class Meta:
        # The list: an account's newest first (`-id`), a page at a time.
        # Unique by account, kind and name: a kind an account keeps one of
        # has no name, so it's one per account; a kind it keeps several of
        # names each. At most one default per kind. No rule names a kind, so
        # a new kind needs none; which kinds have a default is the service's.
        indexes = [
            models.Index(fields=["account_id", "id"], name="connection_acct_id_idx"),
            # The accounts with a connection of a kind, oldest first (`llm_accounts`).
            models.Index(fields=["kind", "id"], name="connection_kind_id_idx"),
            # The background check's next connections, soonest due first.
            models.Index(fields=["kind", "report_due_at", "id"], name="connection_kind_report_due_idx"),
        ]
        constraints = [
            models.UniqueConstraint(fields=["account_id", "kind", "name"], name="uniq_connection_account_kind_name"),
            models.UniqueConstraint(
                fields=["account_id", "kind"], condition=models.Q(is_default=True), name="uniq_connection_default"
            ),
        ]

    def __str__(self) -> str:
        return f"Connection({self.id}, {self.kind})"
