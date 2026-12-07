"""Delete the items of deleted feeds.

Deleting a feed removes it and its sources at once and queues its item log
(a `FeedCleanup` row); this job deletes those items in batches, each its own
transaction, so a large log never holds a feed's locks or one long
transaction. Scheduled every minute (`make up-jobs`; cron in production).
SingleFlightCommand, so a pass that outruns the interval isn't doubled up,
and each pass stops starting batches after a time budget.
"""

import logging
from typing import Any

from common.commands import SingleFlightCommand
from feeds.services import FeedService

logger = logging.getLogger("feeds")


class Command(SingleFlightCommand):
    help = "Delete the items of deleted feeds, in batches."

    def handle(self, *args: Any, **options: Any) -> None:
        done = FeedService.Global.clean_deleted_feeds()
        logger.info(
            "deleted feeds cleaned: %d items deleted, %d feeds finished, %d waiting",
            done.items_deleted,
            done.feeds_finished,
            done.feeds_waiting,
        )
