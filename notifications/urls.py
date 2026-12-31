from django.urls import path

from . import views

app_name = "notifications"

urlpatterns = [
    path("", views.NotificationListView.as_view(), name="list"),
    path("<int:pk>/open/", views.NotificationOpenView.as_view(), name="open"),
    path("settings/", views.PreferencesView.as_view(), name="preferences"),
    path("email-off/<str:token>/", views.EmailOffView.as_view(), name="email_off"),
]
