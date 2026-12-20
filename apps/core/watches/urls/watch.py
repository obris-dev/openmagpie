from common.urls import api_path

from ..views import actions, bower, step_test, summary, watch

urlpatterns = [
    api_path(
        "",
        watch.WatchListCreateView.as_view(),
        name="watch_list_create",
    ),
    api_path(
        "<str:watch_id>",
        watch.WatchDetailView.as_view(),
        name="watch_detail",
    ),
    api_path(
        "<str:watch_id>/actions",
        actions.WatchActionsView.as_view(),
        name="watch_actions",
    ),
    api_path(
        "<str:watch_id>/actions/test",
        step_test.StepTestView.as_view(),
        name="watch_step_test",
    ),
    api_path(
        "<str:watch_id>/fields",
        actions.WatchInputsView.as_view(),
        name="watch_fields",
    ),
    # Its older path, for a web page loaded before the rename.
    api_path(
        "<str:watch_id>/inputs",
        actions.WatchInputsView.as_view(),
        name="watch_inputs",
    ),
    api_path(
        "<str:watch_id>/summary",
        summary.WatchSummaryView.as_view(),
        name="watch_summary",
    ),
    api_path(
        "<str:watch_id>/connect-bower",
        bower.WatchBowerConnectView.as_view(),
        name="watch_connect_bower",
    ),
    # Per-action ops (edit / remove / runs) are NOT nested here ; an action
    # ULID is globally unique, so it's addressed directly at /v1/actions/<id>
    # (see `urls/action.py`). The chain-level list/add stay watch-scoped.
]
