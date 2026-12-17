from common.urls import api_path

from ..views import feed, seek, sources

urlpatterns = [
    api_path(
        "",
        feed.FeedListCreateView.as_view(),
        name="feed_list_create",
    ),
    api_path(
        "<str:feed_id>",
        feed.FeedDetailView.as_view(),
        name="feed_detail",
    ),
    api_path(
        "<str:feed_id>/watches",
        feed.FeedWatchesView.as_view(),
        name="feed_watches",
    ),
    api_path(
        "<str:feed_id>/sources",
        sources.FeedSourcesView.as_view(),
        name="feed_sources",
    ),
    api_path(
        "<str:feed_id>/sources/seek",
        seek.FeedSourcesSeekView.as_view(),
        name="feed_sources_seek",
    ),
    api_path(
        "<str:feed_id>/items",
        feed.FeedItemsView.as_view(),
        name="feed_items",
    ),
]
