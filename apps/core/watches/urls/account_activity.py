"""`/v1/activity`: what happened to items across an account's watches (the list,
by `?outcome=`), `/v1/activity/summary` (the range's figures, each watch's
share, the account's setup) and `/v1/activity/series` (the figures over
time). An account-level read, so a bare mount; one run's
detail stays at `/v1/action-activity/<id>`. Mounted at `/v1/activity` in
`conf.urls`.
"""

from common.urls import api_path

from ..views import account_activity

urlpatterns = [
    api_path("", account_activity.ActivityListView.as_view(), name="activity_list"),
    api_path("summary", account_activity.ActivitySummaryView.as_view(), name="activity_summary"),
    api_path("series", account_activity.ActivitySeriesView.as_view(), name="activity_series"),
]
