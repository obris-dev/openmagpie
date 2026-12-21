"""`/v1/actions/<action_id>` — per-action ops addressed by the action's own
(globally unique) ULID, not nested under its watch.

A WatchAction id uniquely identifies the action AND its account/watch, so
the leaf id is all the route needs ; the watch id would be redundant. The
chain-level list/add stay watch-scoped in `urls/watch.py` (no action id
exists yet there). Mounted at `/v1/actions` in `conf.urls`.

`actions` stays bare (a first-class entity / hub): its own run + delivery
audit hang off it. The audit RECORDS, by contrast, are leaves with no value
apart from their action, so their by-own-id detail routes are parent-qualified
(`/v1/action-activity/<id>`, `/v1/action-deliveries/<id>`) in `urls/activity.py` /
`urls/delivery.py`. The LISTS stay nested here (the action id is already in path).
"""

from common.urls import api_path

from ..views import actions, audit, backfill, step_test

urlpatterns = [
    api_path(
        "<str:action_id>",
        actions.ActionDetailView.as_view(),
        name="action_detail",
    ),
    api_path(
        "<str:action_id>/test",
        step_test.ActionTestView.as_view(),
        name="action_test",
    ),
    api_path(
        "<str:action_id>/move",
        actions.ActionMoveView.as_view(),
        name="action_move",
    ),
    api_path(
        "<str:action_id>/fields",
        actions.ActionInputsView.as_view(),
        name="action_fields",
    ),
    # Its older path, for a web page loaded before the rename.
    api_path(
        "<str:action_id>/inputs",
        actions.ActionInputsView.as_view(),
        name="action_inputs",
    ),
    api_path(
        "<str:action_id>/activity",
        audit.ActionRunsView.as_view(),
        name="action_activity",
    ),
    api_path(
        "<str:action_id>/deliveries",
        audit.ActionDeliveriesView.as_view(),
        name="action_deliveries",
    ),
    api_path(
        "<str:action_id>/backfill",
        backfill.BackfillActionView.as_view(),
        name="action_backfill",
    ),
]
