from common.urls import api_path

from . import views

urlpatterns = [
    api_path("", views.SignalListCreateView.as_view(), name="openbower_signal_list_create"),
    # Before `<signal_id>`, which would take "import" as an id.
    api_path("import", views.SignalImportView.as_view(), name="openbower_signal_import"),
    api_path("<str:signal_id>", views.SignalDetailView.as_view(), name="openbower_signal_detail"),
    api_path("<str:signal_id>/refresh", views.SignalRefreshView.as_view(), name="openbower_signal_refresh"),
    api_path("<str:signal_id>/used-by", views.SignalUsedByView.as_view(), name="openbower_signal_used_by"),
    api_path("<str:signal_id>/watches", views.SignalWatchesView.as_view(), name="openbower_signal_watches"),
]
