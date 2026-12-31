from django.urls import path

from . import views

app_name = "progress_api"

urlpatterns = [path("", views.ProgressView.as_view(), name="overview")]
