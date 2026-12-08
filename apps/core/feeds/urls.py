from common.urls import api_path

from . import views, views_seek, views_sources

urlpatterns = [
    api_path(
        "",
        views.FeedListCreateView.as_view(),
        name="feed_list_create",
    ),
    api_path(
        "<str:feed_id>",
        views.FeedDetailView.as_view(),
        name="feed_detail",
    ),
    api_path(
        "<str:feed_id>/watches",
        views.FeedWatchesView.as_view(),
        name="feed_watches",
    ),
    api_path(
        "<str:feed_id>/sources",
        views_sources.FeedSourcesView.as_view(),
        name="feed_sources",
    ),
    api_path(
        "<str:feed_id>/sources/seek",
        views_seek.FeedSourcesSeekView.as_view(),
        name="feed_sources_seek",
    ),
    api_path(
        "<str:feed_id>/items",
        views.FeedItemsView.as_view(),
        name="feed_items",
    ),
]
