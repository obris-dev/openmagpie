from common.urls import api_path

from . import views

urlpatterns = [
    api_path("", views.WebhookListCreateView.as_view(), name="webhook_list_create"),
    # Before `<webhook_id>`, so "test" isn't read as an id.
    api_path("test", views.WebhookTestView.as_view(), name="webhook_test"),
    api_path("<str:webhook_id>", views.WebhookDetailView.as_view(), name="webhook_detail"),
]
