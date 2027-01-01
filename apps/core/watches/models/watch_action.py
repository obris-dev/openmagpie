import logging

from django.db import models
from django.utils.translation import gettext_lazy as _

from common.models import KIND_MAX_LENGTH, BaseModel
from openmagpie_schema.watch_actions import ActionResource
from openmagpie_schema.watch_enums import ActionResourceKind

logger = logging.getLogger("watches")


class WatchAction(BaseModel):
    """One node in a watch path's linear chain ; a filter or a delivery.

    ONE table, kind-discriminated (see `watches.constants.WatchActionKind`):
    semantic_filter (gates the chain), webhook / log (deliver outward).
    Delivery cadence (instant vs digest) is a field in a delivery action's
    `config`, not its own kind. `config` is the kind-specific blob,
    validated server-side by a kind-keyed Pydantic registry (later
    commit) ; opaque here.

    Ordering is a dense integer `rank` (0..N-1, contiguous) WITHIN a
    path, unique on `(path_id, rank)`. Chain entry = `rank == 0`; "next"
    = `rank + 1` (plain SQL sort, no traversal). Insert/move/delete
    renumber the affected rows in a transaction. A dense sortable column
    also renders the chain for the future flow UI. `kind` is a bare
    CharField (no `choices=`) so a new kind needs no migration.
    """

    account_id = models.CharField(_("account id"), max_length=26)
    path_id = models.CharField(_("path id"), max_length=26)
    # The column now legitimately holds a built-in WatchActionKind OR a registered plugin
    # kind (the union is extensible). help_text still names WatchActionKind (the built-in
    # case) and is left as-is on purpose: rewording it would generate a DB-no-op AlterField
    # migration, which this change deliberately avoids.
    kind = models.CharField(
        _("kind"), max_length=KIND_MAX_LENGTH, help_text=_("WatchActionKind value; selects impl + config contract")
    )
    config = models.JSONField(_("config"), default=dict, help_text=_("Kind-specific config blob, validated per kind"))
    rank = models.PositiveIntegerField(_("rank"), help_text=_("Dense 0-based position within the path"))
    # The resource the step points at (its config's `resource()`: a
    # saved webhook or a saved OpenBower signal it sends to, the LLM
    # connection it runs on, the Slack connection it posts through; "" for none), copied here on every save
    # (`WatchActionService`, `ResourcesMixin`) so the steps using one
    # are one indexed lookup: its Used by, its delete refused while any do.
    # Both "" when it points at none (as the other optional char pointers,
    # `WatchActionRun.prior_run_id`). One per step: a step needing several
    # would move these to a mapping table.
    resource_kind = models.CharField(_("resource kind"), max_length=KIND_MAX_LENGTH, blank=True, default="")
    resource_id = models.CharField(_("resource id"), max_length=26, blank=True, default="")

    class Meta:
        verbose_name = _("watch action")
        verbose_name_plural = _("watch actions")
        constraints = [
            # account_id-first for scoping + index coverage (the scoped
            # "actions in this path" read filters account_id + path_id);
            # (path, rank) is already globally unique.
            models.UniqueConstraint(
                fields=["account_id", "path_id", "rank"],
                name="uniq_watchaction_account_path_rank",
            ),
        ]
        indexes = [
            # A resource's steps, newest first (its Used by and its delete
            # guard): account_id-first, as every scoped read.
            models.Index(
                fields=["account_id", "resource_kind", "resource_id", "id"], name="watchaction_acct_resource_idx"
            ),
        ]

    # The columns `resource` is stored in (a save's update_fields).
    RESOURCE_FIELDS = ("resource_kind", "resource_id")
    # What both hold for a step that points at nothing.
    NO_RESOURCE = ""

    @classmethod
    def names_no_resource(cls) -> models.Q:
        """The steps that point at nothing (a step on the default LLM, its own URL, a kind with none)."""
        return models.Q(resource_kind=cls.NO_RESOURCE)

    @property
    def resource(self) -> ActionResource | None:
        """The resource this step records, or None. A kind this version
        doesn't know (written by a newer one, then rolled back) reads as None,
        logged, so one step can't fail every read of its watch; a write of
        one raises (`ResourcesMixin.resource_of`)."""
        resource = self.known_resource
        if resource is None and self.resource_kind and self.resource_id:
            logger.error("action %s points at a resource of unknown kind %r", self.id, self.resource_kind)
        return resource

    @resource.setter
    def resource(self, resource: ActionResource | None) -> None:
        self.resource_kind, self.resource_id = (
            (resource.kind.value, resource.id) if resource else (self.NO_RESOURCE, self.NO_RESOURCE)
        )

    @property
    def known_resource(self) -> ActionResource | None:
        """`resource` without its log: for a read that only names it (the
        step's `resource_name`), so a kind this version doesn't know isn't
        logged again on every list."""
        if not self.resource_kind or not self.resource_id:
            return None
        try:
            return ActionResource(ActionResourceKind(self.resource_kind), self.resource_id)
        except ValueError:
            return None

    def __str__(self) -> str:
        return f"{self.kind}#{self.rank} ({self.id})"
