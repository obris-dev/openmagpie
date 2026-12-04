from common.urls import api_path

from . import views

urlpatterns = [
    api_path("", views.InstanceView.as_view(), name="instance"),
]
