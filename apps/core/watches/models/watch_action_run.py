from django.db import models
from django.utils.translation import gettext_lazy as _

from common.models import KIND_MAX_LENGTH, BaseModel
from watches.constants import WatchActionRunState


class WatchActionRun(BaseModel):
    """One execution of one WatchAction against one FeedItem ; the
    stateful audit row of the whole pipeline.

    ONE table, `result` is the kind-specific output blob (opaque here,
    validated per kind by the registry). `state` is a bare CharField
    over `watches.constants.WatchActionRunState` (no `choices=`): the runner
    advances the chain to `rank+1` IFF `state == SUCCEEDED`; `GATED` is
    a clean run whose result halts the chain (a filter pass=false).

    `watch_id` is denormalized for cheap watch-scoped queries; the path
    is reachable via the action. `prior_run_id` is blank where its item
    entered the watch and otherwise names an earlier run of the item there.
    Idempotent on `(watch, feed_item, action)`.
    """

    account_id = models.CharField(_("account id"), max_length=26)
    watch_id = models.CharField(_("watch id"), max_length=26)
    action_id = models.CharField(_("action id"), max_length=26)
    # Denormalized from the action (a bare CharField over WatchActionKind, no
    # `choices=`, mirroring WatchAction.kind) so the run's typed result stays
    # renderable even if the action is later deleted. Stamped at enqueue time
    # from the action the caller already holds (no per-run DB lookup). Holds a
    # built-in WatchActionKind OR a registered plugin kind (extensible union);
    # help_text still names WatchActionKind and is left as-is to avoid a DB-no-op
    # AlterField migration.
    kind = models.CharField(
        _("kind"),
        max_length=KIND_MAX_LENGTH,
        default="",
        help_text=_(
            "WatchActionKind value; denormalized from the action so the run's typed result is renderable "
            "even if the action is later deleted"
        ),
    )
    feed_item_id = models.CharField(_("feed item id"), max_length=26)
    state = models.CharField(
        _("state"),
        max_length=16,
        default=WatchActionRunState.PENDING.value,
        help_text=_("WatchActionRunState value"),
    )
    # When this run becomes relevant (the drain claims scheduled_at <= now);
    # for a retryable failure, its next attempt (`retry_at`).
    # A run is "digest" not by any field here but by its ACTION having a
    # WatchActionDigestWindow ; the drain excludes those and the flush
    # batches them, so digest-ness is the action's property, not the run's.
    scheduled_at = models.DateTimeField(_("scheduled at"), null=True, blank=True)
    started_at = models.DateTimeField(_("started at"), null=True, blank=True)
    completed_at = models.DateTimeField(_("completed at"), null=True, blank=True)
    result = models.JSONField(_("result"), default=dict, help_text=_("Kind-specific result blob"))
    error = models.TextField(_("error"), blank=True, default="")
    # Execution attempts ; incremented on each claim (the drain's CAS).
    # The drain stops claiming a run once attempts reaches
    # WATCH_RUN_MAX_ATTEMPTS, so a persistently-failing or worker-crashing
    # run can't retry forever (it stays terminally FAILED). SmallInteger:
    # the value is single-digit (capped at a few), never large.
    attempts = models.PositiveSmallIntegerField(_("attempts"), default=0)
    # An earlier run of the item in the watch: the prior step's run, whether
    # the drain advanced the item or a backfill of a later step picked it
    # from that step's passes; for a first-step run of an item already in
    # the watch (a first-step backfill), its entry. Blank only where the item
    # enters its watch, the one rule every queueing path follows (`_priors`),
    # so a blank prior run is Activity's "entered" (`watchrun_acct_entered_idx`).
    prior_run_id = models.CharField(_("prior run id"), max_length=26, blank=True, default="")
    # The WatchActionDelivery (HTTP call) that carried this run, set when a
    # delivery action's call lands. Blank for non-delivery runs (filters), for
    # the local log action (no HTTP call), and before the call is made.
    delivery_id = models.CharField(_("delivery id"), max_length=26, blank=True, default="")

    class Meta:
        verbose_name = _("watch action run")
        verbose_name_plural = _("watch action runs")
        constraints = [
            # account_id-first for scoping + index coverage; the
            # (watch, feed_item, action) triple is already globally unique
            # (idempotency key for "this action already ran on this item").
            # The item before the step, so an item's runs in a watch are one
            # range: its journey, and whether it's already in the watch (a
            # first-step backfill's entry check).
            models.UniqueConstraint(
                fields=["account_id", "watch_id", "feed_item_id", "action_id"],
                name="uniq_watchactionrun_account_watch_item_action",
            ),
        ]
        indexes = [
            # Cross-tenant reads by state: the reaper's scan of running runs
            # (`reap_stale`, its `state` prefix). Account-agnostic, since the
            # reaper is a Global scan. The drain itself finds work through
            # watchrun_watch_due_idx below.
            models.Index(fields=["state", "scheduled_at"], name="watchrun_state_sched_idx"),
            # Per-action audit log (magpie watch action runs <id>).
            models.Index(fields=["account_id", "action_id", "id"], name="watchrun_acct_action_idx"),
            # The digest flush gathers a digest action's PENDING runs ordered
            # least-tried-then-oldest (WatchActionRunService.digest_batch). This
            # covers the filter (account, action, state) AND the (attempts, id)
            # sort, so each capped slice is an index scan + LIMIT with no sort,
            # even for large multi-slice windows.
            models.Index(
                fields=["account_id", "action_id", "state", "attempts", "id"],
                name="watchrun_digest_gather_idx",
            ),
            # Activity counts: per-(account, action) GROUP BY state over a
            # completed_at window (an action's activity summary, a watch's
            # summary across its chain's actions) or over the unfinished queue
            # (completed_at IS NULL). account+action equality then a completed_at
            # range = an index range scan instead of the action's whole run
            # history; `state` last lets the GROUP BY count from the index
            # where the table's pages allow it. Plain composite (standard SQL,
            # any RDBMS), no Postgres-only covering payload.
            models.Index(
                fields=["account_id", "action_id", "completed_at", "state"],
                name="watchrun_activity_state_idx",
            ),
            # Activity across an account's watches (AccountActivityMixin's
            # `activity_page`, `activity_counts` and `activity_series`): one (state, kind) slice, newest first by when it finished, paged by
            # (completed_at, id). Each list reads one slice per (state, kind) it
            # covers and stops at the page; the summary's counts group the
            # range by (watch, state, kind). State and kind lead as equalities
            # so the slice is already in time order. `watch_id` trails as a key
            # column, not a covering payload: a `?watch=` page checks it on each
            # entry and reads the table only for matches. Partial on finished
            # runs, all its reads' `completed_at >= since` implies: a queued run
            # enters it once, when it finishes, and its claims and retries never
            # touch it (the queue is `watchrun_acct_queue_idx`'s).
            models.Index(
                fields=["account_id", "state", "kind", "-completed_at", "-id", "watch_id"],
                name="watchrun_acct_state_kind_idx",
                condition=models.Q(completed_at__isnull=False),
            ),
            # Activity's waiting list (AccountActivityMixin's `queue_page`, and
            # the queue count in `activity_counts`): the account's queue, newest queued first by id, paged by id. Only
            # unfinished runs are in it, so it's as small as the queue;
            # `watch_id` trails for `?watch=`.
            models.Index(
                fields=["account_id", "-id", "watch_id"],
                name="watchrun_acct_queue_idx",
                condition=models.Q(completed_at__isnull=True),
            ),
            # Activity's entered figure and list (AccountActivityMixin's
            # `_entered`): the runs where an item entered its watch (a blank
            # prior run), newest created first, paged by (created_at, id).
            # Partial on the blank prior run, so it holds the entries: one per
            # item per watch as the queueing keeps them (`_priors`; the index
            # doesn't enforce it); `watch_id` trails for `?watch=`.
            models.Index(
                fields=["account_id", "-created_at", "-id", "watch_id"],
                name="watchrun_acct_entered_idx",
                condition=models.Q(prior_run_id=""),
            ),
            # Telemetry heartbeat rollup (count_by_state_since): a cross-tenant
            # GROUP BY state over a completed_at window. DELIBERATELY account-
            # agnostic (a Global scan, like watchrun_state_sched_idx) -- the
            # account-first indexes above can't serve a bare completed_at range.
            models.Index(fields=["completed_at", "state"], name="watchrun_completed_state_idx"),
            # The drain finds work by watch (services/runs/_drain.py): for each
            # active watch, its oldest due run is one probe here, and a batch
            # of watches' due runs is a range per watch. Only queued runs
            # (pending, or a failure still due a retry) are in it, so a paused
            # watch's backlog is skipped as a whole by skipping its watch, and
            # finished history never enters. The condition must match the
            # drain's filter exactly for the planner to use it.
            models.Index(
                fields=["account_id", "watch_id", "scheduled_at"],
                name="watchrun_watch_due_idx",
                condition=models.Q(
                    state__in=[WatchActionRunState.PENDING.value, WatchActionRunState.FAILED.value],
                    completed_at__isnull=True,
                ),
            ),
        ]

    def __str__(self) -> str:
        return f"run {self.action_id}:{self.feed_item_id} [{self.state}] ({self.id})"
