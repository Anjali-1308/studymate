from django.urls import path

from . import views

app_name = "management_api"

urlpatterns = [path("", views.ManagementView.as_view(), name="overview")]
