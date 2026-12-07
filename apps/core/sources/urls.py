from common.urls import api_path

from . import views

urlpatterns = [
    api_path("", views.SourceKindListView.as_view(), name="source_kind_list"),
]
