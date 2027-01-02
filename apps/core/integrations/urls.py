from common.urls import api_path

from . import views
from .slack import views as slack_views

urlpatterns = [
    api_path("", views.ConnectionListCreateView.as_view(), name="connection_list_create"),
    # Before `<connection_id>`, so "check" and "statuses" aren't read as ids.
    api_path("check", views.ConnectionCheckView.as_view(), name="connection_check"),
    api_path("statuses", views.ConnectionStatusListView.as_view(), name="connection_statuses"),
    api_path("<str:connection_id>", views.ConnectionDetailView.as_view(), name="connection_detail"),
    api_path("<str:connection_id>/check", views.ConnectionCheckNowView.as_view(), name="connection_check_now"),
    api_path("<str:connection_id>/used-by", views.ConnectionUsedByView.as_view(), name="connection_used_by"),
    api_path("<str:connection_id>/watches", views.ConnectionWatchesView.as_view(), name="connection_watches"),
    api_path(
        "<str:connection_id>/slack-channels", slack_views.SlackChannelsView.as_view(), name="connection_slack_channels"
    ),
    api_path("<str:connection_id>/slack-users", slack_views.SlackUsersView.as_view(), name="connection_slack_users"),
]
