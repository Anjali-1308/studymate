from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("goals/", include("goals.urls")),
    path("course/", include("tutor.urls")),
    path("learn/", include("learning_studio.urls")),
    path("notifications/", include("notifications.urls")),
    path("timetable/", include("planner.urls")),
    path("api/v1/", include("config.api_urls")),
    path("", include("dashboard.urls")),
]
