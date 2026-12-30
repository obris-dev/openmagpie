from common.urls import api_path

from . import views

urlpatterns = [
    api_path("app", views.SlackAppView.as_view(), name="slack_app"),
]
