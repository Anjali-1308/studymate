from django.urls import path

from . import views

app_name = "notifications_api"

urlpatterns = [
    path("", views.NotificationListView.as_view(), name="list"),
    path("read/", views.ReadView.as_view(), name="read"),
    path("preferences/", views.PreferencesView.as_view(), name="preferences"),
]
