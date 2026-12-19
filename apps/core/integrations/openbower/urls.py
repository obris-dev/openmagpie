from common.urls import api_path

from . import views

urlpatterns = [
    api_path("", views.SignalListImportView.as_view(), name="openbower_signal_list_import"),
    api_path("<str:signal_id>", views.SignalDetailView.as_view(), name="openbower_signal_detail"),
    api_path("<str:signal_id>/refresh", views.SignalRefreshView.as_view(), name="openbower_signal_refresh"),
]
