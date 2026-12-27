"""A watch's limits, shared by its write shapes (`WatchInput`, `WatchChangeInput`)."""

# The most feeds one watch subscribes to. Bounds every step that walks a
# watch's feeds (the save's checks, locks and inserts, the trigger pass, a
# resume's cursor move) to one small statement each.
WATCH_MAX_FEEDS = 100

# How many steps one path's chain can hold. Far past any real chain; it bounds
# what grows with the chain (a run's journey read, the summary's step list, a
# whole-chain save's renumber) against runaway use.
PATH_MAX_ACTIONS = 128

# The furthest back a start's `occurred_since` goes.
WATCH_OCCURRED_SINCE_MAX_HOURS = 24
