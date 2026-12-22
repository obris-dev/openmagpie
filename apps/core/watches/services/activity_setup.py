"""ActivitySetupService: what an account has set up, for the Activity page's
first-run guide (a feed, a watch, a step of any kind, a live watch, a filter
step, a step that sends to a receiver, any activity at all)."""

from __future__ import annotations

from feeds.services import FeedService
from openmagpie_schema.watch import ActivitySetup
from watches.actions.registry import delivery_action_kinds, filter_kinds

from .runs import WatchActionRunService
from .watches import WatchService


class ActivitySetupService:
    """Account-scoped, read through each record's own service: one query per
    answer, each stopping at the first row except the step kinds, read once
    over the account's steps."""

    def __init__(self, *, account_id: str) -> None:
        if not account_id:
            raise ValueError("ActivitySetupService requires an account_id")
        self.account_id = account_id

    def setup(self) -> ActivitySetup:
        watches = WatchService(account_id=self.account_id)
        # Which kinds filter and which send to a receiver is the action
        # registry's answer, read against the kinds in use.
        kinds = watches.action_svc.kinds_in_use()
        return ActivitySetup(
            feed=bool(FeedService(account_id=self.account_id).list(limit=1)),
            watch=watches.has_watches(),
            step=bool(kinds),
            live_watch=watches.has_watches(live=True),
            filter_step=bool(kinds & filter_kinds()),
            delivery_step=bool(kinds & delivery_action_kinds()),
            activity=WatchActionRunService(account_id=self.account_id).has_runs(),
        )
