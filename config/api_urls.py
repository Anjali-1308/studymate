from django.urls import include, path

urlpatterns = [
    path("auth/", include("accounts.api.urls")),
    path("syllabus/", include("syllabus.api.urls")),
    path("goals/", include("goals.api.urls")),
    path("learn/", include("learning_studio.api.urls")),
    path("manage/", include("dashboard.api.management_urls")),
    path("progress/", include("dashboard.api.urls")),
    path("notifications/", include("notifications.api.urls")),
    path("timetable/", include("planner.api.urls")),
]
