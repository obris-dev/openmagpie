"""`/v1/feed-sources/<source_id>` — one source's detail / delete, addressed by
its own globally-unique ULID, plus `/seek` (move its polling watermark), and
`/check` (check a batch of sources before any feed exists).

A source is a dependent component of its feed (no value apart from it), so its
by-own-id route is parent-qualified, kebab-case ; the feed it belongs to is
resolved server-side, not supplied by the caller. The feed-scoped set lives at
`/v1/feeds/<id>/sources`. Mounted at `/v1/feed-sources` in `conf.urls`.
"""

from common.urls import api_path

from . import views_seek, views_sources

urlpatterns = [
    # Before `<source_id>`, which would otherwise match "check".
    api_path(
        "check",
        views_sources.SourceCheckView.as_view(),
        name="feed_source_check",
    ),
    api_path(
        "<str:source_id>",
        views_sources.SourceDetailView.as_view(),
        name="feed_source_detail_by_id",
    ),
    api_path(
        "<str:source_id>/seek",
        views_seek.SourceSeekView.as_view(),
        name="feed_source_seek_by_id",
    ),
]
